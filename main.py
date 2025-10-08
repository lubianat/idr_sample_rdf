import requests
from tqdm import tqdm
from pathlib import Path
import os
import re
from functools import reduce, lru_cache
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed


OMERO_SERVER = "idr.openmicroscopy.org"
PORT = "4064"
PROJECT = "idr"

SERVER_WITH_PORT = f"{OMERO_SERVER}:{PORT}"
SERVER_URL = f"https://{OMERO_SERVER}"
USERNAME = "public"
PASSWORD = "public"

login_cmd = f"omero login -s {SERVER_WITH_PORT} -u {USERNAME} -w {PASSWORD}"
os.system(login_cmd)

url_projects = f"{SERVER_URL}/api/v0/m/projects/?limit=500&offset=0"
r = requests.get(url_projects)
r.raise_for_status()
project_list = r.json()

url_screens = f"{SERVER_URL}/api/v0/m/screens/?limit=500&offset=0"
r = requests.get(url_screens)
r.raise_for_status()
screen_list = r.json()


print(len(project_list["data"]))

idr_numbers = []
project_based_samples = []
screen_based_samples = []


@lru_cache(maxsize=None)
def fetch_json(url):
    r = requests.get(url)
    r.raise_for_status()
    return r.json()


def process_project(entry):
    idr_number = entry["Name"].split("-")[0]
    if idr_number in idr_numbers:
        return None
    project_id = entry["@id"]
    idr_numbers.append(idr_number)

    datasets_url = entry["url:datasets"]
    local_datasets = fetch_json(datasets_url)  # cached GET

    if len(local_datasets["data"]) >= 1:
        sample_dataset = local_datasets["data"][0]
        dataset_id = sample_dataset["@id"]

        images_url = sample_dataset["url:images"]
        local_images = fetch_json(images_url)  # cached GET

        sample_image = local_images["data"][0]
        image_id = sample_image["@id"]

        return (project_id, dataset_id, image_id)
    else:
        return (project_id, None, None)


def process_screen(entry):
    idr_number = entry["Name"].split("-")[0]
    if idr_number in idr_numbers:
        return None
    screen_id = entry["@id"]
    idr_numbers.append(idr_number)

    plates_url = entry["url:plates"]
    local_plates = fetch_json(plates_url)  # cached GET

    if len(local_plates["data"]) >= 1:
        sample_plate = local_plates["data"][0]
        plate_id = sample_plate["@id"]

        return (screen_id, plate_id)
    else:
        return (screen_id, None)


with ThreadPoolExecutor(max_workers=10) as executor:
    futures = [executor.submit(process_screen, entry) for entry in screen_list["data"]]
    for f in tqdm(as_completed(futures), total=len(futures)):
        result = f.result()
        if result:
            screen_based_samples.append(result)

    futures = [
        executor.submit(process_project, entry) for entry in project_list["data"]
    ]
    for f in tqdm(as_completed(futures), total=len(futures)):
        result = f.result()
        if result:
            project_based_samples.append(result)


tmp_dir = Path(f"{PROJECT}_tmp_ttl")
tmp_dir.mkdir(exist_ok=True)


def export_rdf_task(object_class, oid, out_file):
    if out_file.exists():
        return f"Skipped {object_class}:{oid}"
    cmd = f"omero rdf {object_class}:{oid} -S sample -F turtle --trim-whitespace --file {str(out_file)}"
    exit_code = os.system(cmd)
    if exit_code != 0:
        return f"Warning: RDF export for {object_class}:{oid} failed"
    return f"Done {object_class}:{oid}"


tasks = []

for id_set in project_based_samples:
    object_classes = ["Project", "Dataset", "Image"]
    for i, o in enumerate(object_classes):
        oid = id_set[i]
        if not oid:
            continue
        out_file = tmp_dir / f"{o.lower()}_{oid}.ttl"
        tasks.append((o, oid, out_file))  # collect work units

# NEW: parallel export
with ProcessPoolExecutor(max_workers=5) as executor:  # 5 workers = gentle parallelism
    futures = [executor.submit(export_rdf_task, *t) for t in tasks]
    for f in tqdm(
        as_completed(futures), total=len(futures), desc="Exporting RDF (parallel)"
    ):
        result = f.result()
        if result and "Warning" in result:
            print(result)

screen_tasks = []
for id_set in screen_based_samples:
    object_classes = ["Screen", "Plate"]
    for i, o in enumerate(object_classes):
        oid = id_set[i]
        if not oid:
            continue
        out_file = tmp_dir / f"{o.lower()}_{oid}.ttl"
        screen_tasks.append((o, oid, out_file))  # collect work units

# NEW: parallel export
with ProcessPoolExecutor(max_workers=5) as executor:  # 5 workers = gentle parallelism
    futures = [executor.submit(export_rdf_task, *t) for t in screen_tasks]
    for f in tqdm(
        as_completed(futures), total=len(futures), desc="Exporting RDF (parallel)"
    ):
        result = f.result()
        if result and "Warning" in result:
            print(result)


# Step 4: Concatenate all TTLs
with open(f"{PROJECT}_samples.ttl", "w") as outfile:
    ttls = list(tmp_dir.glob("*.ttl"))
    for ttl in ttls:
        if ttl.exists():
            with open(ttl, "r") as infile:
                outfile.write(infile.read())

# Step 5: Clean up with rdflib
from rdflib import Graph

g = Graph()
g.parse(f"{PROJECT}_samples.ttl")
g.serialize(destination=f"{PROJECT}_samples_reserialized.ttl")
