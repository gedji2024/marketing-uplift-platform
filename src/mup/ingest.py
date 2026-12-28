"""Download both public files, check their SHA-256, add a row number. Data is never committed."""
import hashlib
import io
import urllib.request
import zipfile

import pandas as pd

from .common import RAW

FILES = {
    "hillstrom.csv": ("http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv",
                      "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"),
    "bank.zip": ("https://archive.ics.uci.edu/static/public/222/bank+marketing.zip",
                 "e0bf5f5de5b846e2f18e9d90606637267d46dfa260e0f17bb12e605db5efbeb4"),
}


def fetch(name):
    path = RAW / name
    url, want = FILES[name]
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        path.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != want:
        raise ValueError(f"{name}: checksum {got} differs from the recorded {want}")
    return path


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW.parent / "marts").mkdir(exist_ok=True)
    h = pd.read_csv(fetch("hillstrom.csv"), dtype=str, keep_default_na=False)
    outer = zipfile.ZipFile(fetch("bank.zip"))
    inner = zipfile.ZipFile(io.BytesIO(outer.read("bank-additional.zip")))
    b = pd.read_csv(inner.open("bank-additional/bank-additional-full.csv"), sep=";", dtype=str, keep_default_na=False)
    assert (len(h), len(b)) == (64000, 41188)
    for name, d in (("hillstrom", h), ("bank", b)):
        d.insert(0, "row_id", range(1, len(d) + 1))
        d.to_csv(RAW / f"{name}_raw.csv", index=False)
    print("ingested", len(h), len(b))


if __name__ == "__main__":
    main()
