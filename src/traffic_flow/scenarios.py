"""4 kịch bản lưu lượng: low, normal, high, asymmetric (W2-01)."""
import random

from .flow_generator import make_vehicle, write_routes

# Lưu lượng giả định xe theo giờ cho từng hướng vào
SCENARIOS = {
    "low": {"N": 250, "S": 250, "E": 250, "W": 250},
    "normal": {"N": 600, "S": 600, "E": 600, "W": 600},
    "high": {"N": 1200, "S": 1200, "E": 1200, "W": 1200},
    "asymmetric": {"N": 1100, "S": 1100, "E": 300, "W": 300},
}
VEHICLE_MIX = {"motorcycle": 0.65, "car": 0.28, "bus": 0.03, "truck": 0.04}


def generate_scenario_routes(scenario_name: str, duration_sec: int,
                             output_rou_path: str, seed: int = 42) -> str:
    if scenario_name not in SCENARIOS:
        raise ValueError(f"Không có kịch bản '{scenario_name}'. Chọn: {list(SCENARIOS)}")
    rng = random.Random(seed)
    vehicles = []
    for direction, veh_per_hour in SCENARIOS[scenario_name].items():
        t = rng.expovariate(veh_per_hour / 3600)  # xe đến theo phân phối Poisson
        while t < duration_sec:
            vtype = rng.choices(list(VEHICLE_MIX), weights=VEHICLE_MIX.values())[0]
            vehicles.append(make_vehicle(rng, t, direction, vtype))
            t += rng.expovariate(veh_per_hour / 3600)
    return write_routes(vehicles, output_rou_path)


if __name__ == "__main__":
    for name in SCENARIOS:
        print("Đã tạo", generate_scenario_routes(name, 3600, f"sumo_env/routes/{name}.rou.xml"))