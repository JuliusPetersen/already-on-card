"""Download the public inputs once into .cache/. Files that are already there are kept."""
from pathlib import Path
from urllib.request import Request, urlopen

CACHE = Path(__file__).resolve().parent.parent / ".cache"
SOURCES = {
    "space2024.zip": "https://www.ecb.europa.eu/stats/ecb_surveys/space/shared/pdf/2024_SPACE_microdata.en.zip",
    "space2022.zip": "https://www.ecb.europa.eu/stats/ecb_surveys/space/shared/pdf/2022_SPACE_microdata.zip",
    "space2026_charts.xlsx": "https://www.ecb.europa.eu/stats/ecb_surveys/space/shared/pdf/ecb.space2026_charts.en.xlsx",
    "ecb_card_payments_per_person.csv": "https://data-api.ecb.europa.eu/service/data/PAY/"
    "H..W0.CP0.1._Z.N.PN_R_POP?startPeriod=2022-S1&format=csvdata",
    "eurostat_population_2024.json": "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/demo_pjan"
    "?format=JSON&sex=T&time=2024&age=TOTAL&age=Y_LT1&" + "&".join(f"age=Y{a}" for a in range(1, 18))
    + "&" + "&".join(f"geo={g}" for g in "AT BE HR CY EE FI FR EL IE IT LV LT LU MT PT SK SI ES".split()),
}


def main():
    CACHE.mkdir(exist_ok=True)
    for name, url in SOURCES.items():
        target = CACHE / name
        if target.exists() and target.stat().st_size > 0:
            print("kept   ", name)
            continue
        with urlopen(Request(url, headers={"User-Agent": "research-script"}), timeout=60) as r:
            target.write_bytes(r.read())
        print("fetched", name, target.stat().st_size)


if __name__ == "__main__":
    main()
