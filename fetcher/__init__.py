import asyncio
import json
from datetime import datetime
from pathlib import Path

from .data import *
from .utils import mix_soup, process_products, apply_filter, fetch_html, Fetcher

CWD = Path.cwd()


async def async_process_urls():
    pricing_folder = CWD / "pricing"
    html_path = pricing_folder / "html"
    pricing_data_file = pricing_folder / "pricing_data.json"

    if not pricing_folder.exists():
        pricing_folder.mkdir()
    if not html_path.exists():
        html_path.mkdir()
    if not pricing_data_file.exists():
        pricing_data_file.touch()

    # Delete all html files in the html folder
    for html_file in html_path.iterdir():
        html_file.unlink()

    list_of_dict = [
        INTEL_MOBO_URLS,
        INTEL_CPU_URLS,
        AMD_MOBO_URLS,
        AMD_CPU_URLS,
        RAM_URLS,
        PSU_URLS,
        GPU_URLS,
        M2_NVME_URLS,
        SATA_SSD_URLS,
    ]

    pricing_data: dict = {
        "__fetched__": datetime.now().isoformat(),
    }

    async with Fetcher() as fetcher:
        for d in list_of_dict:
            for k, v in d.items():
                file = html_path / f"{k}.html"

                if file.exists():
                    file_data = file.read_text()
                else:
                    file_data = await fetch_html(fetcher, v, file)

                soup = mix_soup(file_data)
                products = process_products(soup)
                # pass key in to apply filter based on category
                pricing_data[k] = apply_filter(k, products)

    pricing_data_file.write_text(json.dumps(pricing_data, indent=4))


def process_urls():
    asyncio.run(async_process_urls())
