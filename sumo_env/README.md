# Nút giao 4 hướng (W1-03)
- tls_id: J0. Edge vào: N2J, E2J, S2J, W2J. Edge ra: J2N, J2E, J2S, J2W.
- Làn _0: thẳng + rẽ phải; _1: thẳng; _2: rẽ trái.
- Pha xanh 0, 2, 4, 6 (NS thẳng, NS trái, EW thẳng, EW trái); vàng 1, 3, 5, 7 (3 s).
- Chạy: python sumo_env/network/build_network.py
  rồi: sumo-gui -c sumo_env/configs/sim.sumocfg
