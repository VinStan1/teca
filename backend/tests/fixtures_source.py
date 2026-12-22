from PIL import Image, ImageDraw
from app.db import MODE, SOURCE


def create(root=SOURCE):
    assert MODE == "test" and str(root).startswith("/tmp/")
    for i, name in enumerate(
        [
            "ZAGOR/Zagor_1_front.jpg",
            "ZAGOR/Zagor_1_front (1).jpg",
            "ZAGOR/Zagor_1_back.jpg",
            "ZAGOR/Zagor_1_front_copia.jpg",
            "Fototavoleoriginali/DSCN2148.JPG",
        ]
    ):
        f = root / name
        f.parent.mkdir(exist_ok=True, parents=True)
        j = 0 if i == 1 else i
        im = Image.new(
            "RGB",
            (500, 730) if i != 4 else (850, 550),
            ["#E6B456", "#E6B456", "#B65A48", "#387564", "#efebdc"][j],
        )
        g = ImageDraw.Draw(im)
        g.text((35, 36), "T E C A  /  0" + str(j + 1), font_size=22, fill="black")
        g.text(
            (28, 80),
            ["BOSCO", "BOSCO", "RETRO", "ONDA", "STUDIO"][j],
            font_size=91,
            fill="black",
        )
        for a in range(10, 360, 14):
            g.arc(
                (45, 200, 445, 600),
                start=a,
                end=a + 9,
                fill="#302d26",
                width=(a // 2) + 1,
            )
        im.save(f)


if __name__ == "__main__":
    create()
