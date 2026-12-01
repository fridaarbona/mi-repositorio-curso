"""Pruebas del motor: traduce programas, ejecuta el TAC en un simulador y lo compara con Python."""
import os
import random
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from lr import Gramatica, TablaSLR, tokenizar
from motor import Analizador, cargar_acciones, parsear_declaraciones

G = Gramatica(open(os.path.join(AQUI, "gramatica.txt"), encoding="utf-8").read())
T = TablaSLR(G)
ACC = cargar_acciones(open(os.path.join(AQUI, "acciones.sdt"), encoding="utf-8").read(), G)
DECL = parsear_declaraciones("A: int[10][20]; V: int[10]")
BASES = {"A": 1000, "V": 5000}


def traducir(fuente, inicio=100):
    an = Analizador(T, ACC, DECL, inicio)
    an.correr_auto(tokenizar(fuente, G.terminales))
    return an.maq


OP = r"(dir_base\(\w+\)|\w+)"


def simular(maq, inicio, env, mem, limite=20000):
    def val(t):
        m = re.fullmatch(r"dir_base\((\w+)\)", t)
        if m:
            return BASES[m.group(1)]
        return int(t) if re.fullmatch(r"\d+", t) else env[t]
    pc, pasos = inicio, 0
    while pc in maq.codigo:
        pasos += 1
        assert pasos < limite, "posible bucle infinito"
        s = maq.codigo[pc]
        pc += 1
        if m := re.fullmatch(r"goto (\d+)", s):
            pc = int(m[1])
        elif m := re.fullmatch(rf"if {OP} (<=|>=|==|!=|<>|<|>) {OP} goto (\d+)", s):
            a, b = val(m[1]), val(m[3])
            if {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b, "==": a == b}.get(m[2], a != b):
                pc = int(m[4])
        elif m := re.fullmatch(rf"LOAD (\w+), {OP}", s):
            env[m[1]] = mem[val(m[2])]
        elif m := re.fullmatch(rf"STORE {OP}, {OP}", s):
            mem[val(m[1])] = val(m[2])
        elif m := re.fullmatch(rf"(\w+) = {OP} ([-+*/]) {OP}", s):
            a, b = val(m[2]), val(m[4])
            env[m[1]] = {"+": a + b, "-": a - b, "*": a * b}.get(m[3], a // b if m[3] == "/" else 0)
        elif m := re.fullmatch(rf"(\w+) = {OP}", s):
            env[m[1]] = val(m[2])
        else:
            raise AssertionError(f"instrucción desconocida: {s!r}")
    assert pc == maq.sig, f"salió a {pc}, se esperaba {maq.sig}"


def dir_a(i, j):
    return BASES["A"] + (i * 20 + j) * 4


# (fuente, referencia en Python sobre env y mem)
def ref1(e, m):
    e["x"] = 1 if m[BASES["V"] + 4 * e["i"]] < m[dir_a(e["i"], e["j"])] else 2


def ref2(e, m):
    e["s"], e["i"] = 0, 0
    while e["i"] < e["n"] and not (e["s"] > 20):
        e["s"] = e["s"] + e["i"] * 2
        e["i"] = e["i"] + 1


def ref3(e, m):
    while True:
        e["x"] -= 3
        e["y"] += 1
        if e["x"] <= 0 or e["y"] >= 5:
            break


def ref4(e, m):
    if e["a"] < e["b"]:
        e["x"] = 1 if e["c"] < e["d"] else 2


def ref5(e, m):
    m[dir_a(e["i"], e["j"])] = m[BASES["V"] + 4 * e["i"]] + m[dir_a(e["j"], e["i"])] * 2


def ref6(e, m):
    if e["a"] == e["b"]:
        e["x"] = 5
        e["y"] = e["x"] + 1
    else:
        e["y"] = 0 - 1


def ref7(e, m):
    e["x"] = (e["a"] + e["b"]) * e["c"] - e["d"] // 2 + e["a"] * e["b"]


def ref8(e, m):
    if (e["a"] < e["b"]) or ((e["c"] < e["d"]) and not (e["e"] == e["f"])):
        e["x"] = 1
    else:
        e["x"] = 0


def ref9(e, m):
    if not (e["a"] < e["b"]):
        e["x"] = 1


def ref10(e, m):
    while e["a"] < e["b"]:
        if e["a"] == 3:
            e["x"] = e["x"] + 1
        e["a"] = e["a"] + 1


CASOS = [
    ("if (V[i] < A[i][j]) x = 1; else x = 2;", ref1),
    ("s = 0; i = 0; while (i < n and not (s > 20)) { s = s + i * 2; i = i + 1; }", ref2),
    ("repeat { x = x - 3; y = y + 1; } until (x <= 0 or y >= 5)", ref3),
    ("if (a < b) if (c < d) x = 1; else x = 2;", ref4),
    ("A[i][j] = V[i] + A[j][i] * 2;", ref5),
    ("if (true and (a == b or false)) { x = 5; y = x + 1; } else y = 0 - 1;", ref6),
    ("x = (a + b) * c - d / 2 + a * b;", ref7),
    ("if (a < b || c < d && !(e == f)) x = 1; else x = 0;", ref8),
    ("if (not (a < b)) x = 1;", ref9),
    ("while (a < b) { if (a == 3) x = x + 1; a = a + 1; }", ref10),
]


def main():
    random.seed(7)
    # 1) El ejemplo del curso, con numeración exacta
    maq = traducir("if (V[i] < A[i][j]) x = 1; else x = 2;")
    esperado = ["t1 = i * 4", "t2 = dir_base(V) + t1", "LOAD t3, t2", "t4 = i * 20", "t5 = t4 + j",
                "t6 = t5 * 4", "t7 = dir_base(A) + t6", "LOAD t8, t7", "if t3 < t8 goto 110",
                "goto 112", "x = 1", "goto 113", "x = 2"]
    real = [maq.codigo[n] for n in sorted(maq.codigo)]
    assert real == esperado, "\n".join(real)
    assert min(maq.codigo) == 100 and maq.sig == 113
    print("OK  traza del curso: 100–112, salida 113")

    # 2) Pruebas diferenciales: TAC simulado vs. Python
    for fuente, ref in CASOS:
        maq = traducir(fuente)
        for _ in range(60):
            env = {k: random.randint(0, 9) for k in "abcdefijnxyst"}
            env["n"] = random.randint(0, 12)
            mem = {}
            for i in range(10):
                mem[BASES["V"] + 4 * i] = random.randint(0, 30)
                for j in range(20):
                    mem[dir_a(i, j)] = random.randint(0, 30)
            e1, m1 = dict(env), dict(mem)
            e2, m2 = dict(env), dict(mem)
            simular(maq, 100, e1, m1)
            ref(e2, m2)
            for k in "abcdefijnxy":
                assert e1[k] == e2[k], f"{fuente!r}: difiere {k}: {e1[k]} ≠ {e2[k]} con {env}"
            assert m1 == m2, f"{fuente!r}: la memoria difiere"
        print(f"OK  {fuente}")
    print("\nTodas las pruebas pasaron.")


if __name__ == "__main__":
    main()
