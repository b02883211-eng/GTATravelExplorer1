"""Завантажує фото напрямків у assets/photos перед збіркою."""
import time
from pathlib import Path
from PySide6.QtGui import QImage
from gta import core
out = Path(__file__).parent / "assets" / "photos"; out.mkdir(parents=True, exist_ok=True)
for title in {p[5] for p in core.PLACES.values()}:
    for attempt in range(3):
        try:
            data = core.photo(title)
            if data and not QImage.fromData(data).isNull(): (out / f"{title}.img").write_bytes(data)
            break
        except Exception as e:
            print("photo retry:", ascii(title), type(e).__name__)
            time.sleep(2 * (attempt + 1))
