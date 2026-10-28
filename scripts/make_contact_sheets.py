from pathlib import Path
import sys
from PIL import Image, ImageDraw


src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/private/tmp/fsd_handbook_render_final")
pages = sorted(src.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[1]))
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/private/tmp/fsd_handbook_contacts_final")
out.mkdir(exist_ok=True)

for group_start in range(0, len(pages), 4):
    images = []
    for path in pages[group_start : group_start + 4]:
        image = Image.open(path).convert("RGB")
        image.thumbnail((620, 880))
        canvas = Image.new("RGB", (640, 930), "white")
        x = (640 - image.width) // 2
        canvas.paste(image, (x, 35))
        draw = ImageDraw.Draw(canvas)
        draw.text((15, 10), path.stem, fill="black")
        images.append(canvas)

    rows = (len(images) + 1) // 2
    sheet = Image.new("RGB", (1280, 930 * rows), (225, 225, 225))
    for index, image in enumerate(images):
        sheet.paste(image, ((index % 2) * 640, (index // 2) * 930))
    sheet.save(out / f"contact-{group_start // 4 + 1}.jpg", quality=88)

print(f"pages={len(pages)} contacts={len(list(out.glob('contact-*.jpg')))}")
