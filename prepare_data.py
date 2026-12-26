import sys
import subprocess
import zipfile
import shutil
from pathlib import Path
from urllib.request import urlretrieve

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"
    "1797833337810-zippto_night_owl_v1.1.zip"
)


def prepare_data():

    DATA.mkdir(exist_ok=True)
    OUTPUT.mkdir(exist_ok=True)

    required_files = [
        OUTPUT / "orders_with_margin.csv",
        DATA / "experiment_assignment.csv",
        OUTPUT / "store_nights.csv",
        OUTPUT / "experiment_results.csv",
        OUTPUT / "weekly_experiment.csv",
        OUTPUT / "business_answers.csv",
        OUTPUT / "cleaning_summary.csv",
        OUTPUT / "randomisation_balance.csv",
        OUTPUT / "experiment_summary.csv",
        OUTPUT / "data_quality_report.csv"
    ]

    if all(file.exists() for file in required_files):
        print("Dashboard data is ready.")
        return

    raw_files = [
        "orders.csv",
        "customers.csv",
        "stores.csv",
        "riders.csv",
        "experiment_assignment.csv",
        "cost_sheet.json",
        "cost_rider_by_hour.csv"
    ]

    if not all((DATA / name).exists() for name in raw_files):

        zip_path = BASE / "dataset.zip"

        print("Downloading official dataset...")
        urlretrieve(DATASET_URL, zip_path)

        with zipfile.ZipFile(zip_path) as archive:

            for member in archive.infolist():

                name = Path(member.filename).name

                if name in raw_files:

                    with archive.open(member) as source:
                        with open(DATA / name, "wb") as target:
                            shutil.copyfileobj(source, target)

        zip_path.unlink()

    scripts = [
        "clean_data.py",
        "unit_economics.py",
        "answer_questions.py",
        "experiment.py"
    ]

    for script in scripts:

        print(f"Running {script}...")

        subprocess.run(
            [sys.executable, str(BASE / script)],
            cwd=BASE,
            check=True
        )

    missing = [
        str(file) for file in required_files
        if not file.exists()
    ]

    if missing:
        raise RuntimeError(
            f"Missing dashboard files: {missing}"
        )

    print("Dashboard data preparation completed.")


if __name__ == "__main__":
    prepare_data()