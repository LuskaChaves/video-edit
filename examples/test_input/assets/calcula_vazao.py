# Método racional: Q = C·i·A / 360
def vazao(c, i, a_ha):
    return c * i * a_ha / 360  # m³/s

for bueiro in trecho.bueiros:
    q = vazao(0.7, 120, bueiro.area)
    bueiro.dimensionar(q)
