"""Sinh file .rou.xml cho SUMO, gồm bộ chuyển đổi CSV đếm xe (W2-01)."""
import csv
import random
import sys
from pathlib import Path

VTYPES = {  # tên: (vClass, chiều dài m, minGap m)
    "motorcycle": ("motorcycle", 2.0, 1.0),
    "car": ("passenger", 4.5, 2.5),
    "bus": ("bus", 12.0, 2.5),
    "truck": ("truck", 8.0, 2.5),
}
# Hướng ra khi: rẽ phải, đi thẳng, rẽ trái
MOVES = {"N": "WSE", "E": "NWS", "S": "ENW", "W": "SEN"}
TURN_RATIOS = (0.15, 0.65, 0.20)  # giả định: phải, thẳng, trái


def make_vehicle(rng, depart, direction, vtype):
    target = rng.choices(MOVES[direction], weights=TURN_RATIOS)[0]
    return (depart, direction, target, vtype)


def write_routes(vehicles, output_rou_path):
    path = Path(output_rou_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<routes>"]
    for name, (vclass, length, gap) in VTYPES.items():
        lines.append(f'    <vType id="{name}" vClass="{vclass}" length="{length}" minGap="{gap}"/>')
    for i, (depart, src, dst, vtype) in enumerate(sorted(vehicles)):  # SUMO cần xếp theo giờ
        lines.append(
            f'    <vehicle id="veh{i}" type="{vtype}" depart="{depart:.2f}" '
            f'departLane="best" departSpeed="max">'
            f'<route edges="{src}2J J2{dst}"/></vehicle>')
    lines.append("</routes>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def csv_to_sumo_routes(csv_path: str, output_rou_path: str, seed: int = 42) -> str:
    """CSV cột: time_interval_start,time_interval_end,direction,vehicle_type,count."""
    rng = random.Random(seed)
    vehicles = []
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            start = float(row["time_interval_start"])
            end = float(row["time_interval_end"])
            direction = row["direction"].strip().upper()
            vtype = row["vehicle_type"].strip().lower()
            count = int(row["count"])
            if direction not in MOVES or vtype not in VTYPES or end <= start or count < 0:
                raise ValueError(f"Dữ liệu sai ở dòng {line_no}: {row}")
            for _ in range(count):  # giữ đúng số xe, rải ngẫu nhiên trong khoảng
                vehicles.append(make_vehicle(rng, rng.uniform(start, end), direction, vtype))
    return write_routes(vehicles, output_rou_path)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Cách dùng: python -m src.traffic_flow.flow_generator <file.csv> <file.rou.xml>")
    print("Đã tạo", csv_to_sumo_routes(sys.argv[1], sys.argv[2]))