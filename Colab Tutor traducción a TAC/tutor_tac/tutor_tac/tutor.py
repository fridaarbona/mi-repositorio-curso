"""Tutor de consola: el alumno traza a mano la traducción a código de tres direcciones (TAC),
siguiendo el orden de las reducciones y aplicando las acciones semánticas del SDT cargado.

Uso rápido:   python tutor.py                       (pide el código y las declaraciones)
              python tutor.py -c "if (a<b) x=1;"     (código por línea de comandos)
              python tutor.py --demo -c "..."        (muestra la traza resuelta, para preparar la clase)
              python tutor.py --examen               (el alumno también identifica la producción a reducir)
"""
import argparse
import ast
import os
import re
import sys
from collections import Counter

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

from lr import (ErrorGramatica, ErrorLexico, ErrorSintactico, Gramatica, TablaSLR, normalizar,
                tokenizar)
from motor import (Analizador, ErrorSemantico, cargar_acciones, parsear_declaraciones)


# ---------------------------------------------------------------------------------------------
# Formato y comparación de respuestas
# ---------------------------------------------------------------------------------------------
def fmt_v(v):
    if isinstance(v, list):
        return "{" + ", ".join(map(str, v)) + "}"
    return str(v)


def fmt_paso(paso):
    if paso.tipo == "backpatch":
        return "; ".join(f"{i}: {t}" for i, t in paso.esperado) or "(ninguna)"
    return fmt_v(paso.esperado)


_TOK = re.compile(r"\d+(?:\.\d+)?|[A-Za-z_]\w*|<=|>=|==|!=|<>|\S")


def canon(txt):
    """Descompone una instrucción/valor en elementos comparables (ignora espacios y mayúsculas de LOAD/goto)."""
    out = []
    for t in _TOK.findall(txt):
        if t == "?" or set(t) == {"_"}:
            t = "_"
        elif t.upper() in ("LOAD", "STORE"):
            t = t.upper()
        elif t.lower() in ("goto", "if"):
            t = t.lower()
        out.append(t)
    return out


def _leer_lista(txt):
    t = txt.strip().lower()
    if t in ("{}", "[]", "∅", "vacia", "vacía", "-", "nada", "ninguna"):
        return []
    if re.search(r"[a-záéíóúñ]", t):
        return None
    return sorted(set(int(x) for x in re.findall(r"\d+", t)))


def _cmp_lista(esp, resp):
    mi = _leer_lista(resp)
    if mi is None:
        return False, "Una lista se escribe como {100, 102}, o {} si está vacía."
    if mi == sorted(set(esp)):
        return True, ""
    if len(mi) < len(esp):
        return False, "Te faltan elementos."
    if len(mi) > len(esp):
        return False, "Te sobran elementos."
    return False, "La cantidad de elementos es correcta, pero alguno no coincide."


def _cmp_num(esp, resp):
    m = re.fullmatch(r"\s*(-?\d+)\s*", resp)
    if not m:
        return False, "Aquí se espera un número entero."
    v = int(m.group(1))
    if v == esp:
        return True, ""
    return False, "Tu valor es mayor que el correcto." if v > esp else "Tu valor es menor que el correcto."


def _cmp_texto(esp, resp, instruccion):
    a, b = canon(esp), canon(resp)
    if a == b:
        return True, ""
    if instruccion:
        if len(a) != len(b):
            return False, (f"La instrucción correcta tiene {len(a)} elementos (operandos, operadores y signos) "
                           f"y la tuya {len(b)}.")
        pos = [i + 1 for i, (x, y) in enumerate(zip(a, b)) if x != y]
        return False, f"La forma coincide, pero difieren los elementos en las posiciones {pos}."
    if len(a) == 1 and re.fullmatch(r"t\d+", a[0]):
        if len(b) == 1 and re.fullmatch(r"t\d+", b[0]):
            return False, "Es un temporal, pero no el que corresponde (cuenta los temporales creados)."
        return False, "Aquí corresponde un temporal."
    return False, "El valor no coincide."


def _cmp_backpatch(esp, resp):
    if not esp:
        if _leer_lista(resp) == []:
            return True, ""
        return False, "Revisa si la lista tiene elementos."
    if _leer_lista(resp) == []:
        return False, "Hay instrucciones que completar."
    dado = {}
    for trozo in [x for x in re.split(r"[;\n]", resp) if x.strip()]:
        m = re.match(r"\s*(\d+)\s*[:.)]?\s*(.*\S)\s*$", trozo)
        if not m:
            return False, "Escribe cada instrucción como «n: instrucción», separadas con «;»."
        dado[int(m.group(1))] = canon(m.group(2))
    ok = {i: canon(t) for i, t in esp}
    if dado == ok:
        return True, ""
    if set(dado) != set(ok):
        return False, "Faltan instrucciones." if set(dado) < set(ok) else "Alguna de las instrucciones que escribiste no se completa aquí."
    return False, "Los números de instrucción son correctos, pero alguna no quedó como debe (revisa el destino)."


def comparar(paso, resp):
    esp = paso.esperado
    if paso.tipo == "backpatch":
        return _cmp_backpatch(esp, resp)
    if isinstance(esp, list):
        return _cmp_lista(esp, resp)
    if isinstance(esp, int):
        return _cmp_num(esp, resp)
    return _cmp_texto(esp, resp, paso.tipo == "emit")


AYUDA_FUNC = {
    "makelist": "makelist(i) crea una lista con la dirección i de UNA instrucción cuyo salto está pendiente.",
    "merge": "merge(l₁, l₂, …) une las listas en una sola.",
    "vacia": "vacia() es la lista vacía: {}.",
    "newtemp": "newtemp() entrega un temporal nuevo: t1, t2, … en el orden en que se crean.",
    "nextinstr": "nextinstr es el número de la siguiente instrucción que se emitirá.",
    "dir_base": "dir_base(A) es la dirección base del arreglo A (se escribe tal cual).",
    "ancho": "ancho(A) es el tamaño en bytes de cada elemento de A.",
    "tam_dim": "tam_dim(A, k) es el número de elementos de la dimensión k de A.",
    "backpatch": "backpatch(lista, d) completa con el destino d el salto pendiente de cada instrucción de la lista.",
    "emit": "emit(…) escribe la instrucción en la posición nextinstr y avanza nextinstr; «_» es un destino pendiente.",
}


def _funciones(nodo):
    vistas = []
    for n in ast.walk(nodo):
        nombre = n.func.id if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) else \
            "nextinstr" if isinstance(n, ast.Name) and n.id == "nextinstr" else None
        if nombre in AYUDA_FUNC and nombre not in vistas:
            vistas.append(nombre)
    return vistas


ECO_MANUAL = None      # None = automático; False = nunca repetir lo tecleado (--sin-eco)


def leer_consola(prompt):
    """input() que garantiza que se vea lo que se teclea, incluso en entornos sin eco."""
    if ECO_MANUAL is False or "ipykernel" in sys.modules:      # Jupyter/Colab ya muestran lo tecleado
        return input(prompt)
    if sys.stdin.isatty():
        try:
            import termios
            fd = sys.stdin.fileno()
            attrs = termios.tcgetattr(fd)
            attrs[3] |= termios.ECHO
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except Exception:
            pass
        return input(prompt)
    resp = input(prompt)
    print(resp)
    return resp


class Salir(Exception):
    pass


# ---------------------------------------------------------------------------------------------
class Tutor:
    def __init__(self, tabla, acciones, decls, inicio=100, examen=False, auto_copias=False,
                 intentos=4, demo=False, entrada=leer_consola, salida=print):
        self.tabla, self.g, self.acciones, self.decls = tabla, tabla.g, acciones, decls
        self.inicio, self.examen, self.auto_copias = inicio, examen, auto_copias
        self.intentos, self.demo, self.leer, self.p = intentos, demo, entrada, salida
        self.stats = Counter()

    # ---- sesión -------------------------------------------------------------------------
    def sesion(self, codigo):
        tokens = tokenizar(codigo, self.g.terminales)
        previo = Analizador(self.tabla, self.acciones, self.decls, self.inicio)
        total = previo.correr_auto(tokens)            # detecta errores antes de molestar al alumno
        self.stats = Counter()
        self.p(f"\nCódigo: {codigo}")
        self.p("Tokens: " + " ".join(self._tok(t) for t in tokens[:-1]))
        self.p(f"Se harán {total} reducciones. Comandos: «?» pista · «ver» solución · «pila» · «codigo» · "
               f"«gramatica» · «salir»")
        if self.examen:
            self._ver_gramatica()
        an = Analizador(self.tabla, self.acciones, self.decls, self.inicio)
        an.iniciar(tokens)
        self.an, n, buf = an, 0, []
        for ev in an.eventos():
            if ev[0] == "desplazar":
                buf.append(self._tok(ev[1]))
                continue
            if buf:
                self.p("\n  → se desplazan: " + "  ".join(buf))
                buf = []
            n += 1
            self._reduccion(n, total, *ev[1:])
        self._final()

    @staticmethod
    def _tok(t):
        return t.tipo if t.tipo == t.lexema else f"{t.tipo}({t.lexema})"

    # ---- una reducción ------------------------------------------------------------------
    def _reduccion(self, n, total, p, hijos, tok, pasos):
        an = self.an
        self.p("\n" + "─" * 72)
        self.p(f"Reducción {n}/{total}")
        self.p("Pila: " + (" ".join(s.nombre for s in an.simbolos) or "(vacía)")
               + f"   │ siguiente token: {self._tok(tok)}")
        if not self.examen:
            self.p(f"nextinstr = {an.maq.sig}   │ temporales creados: {an.maq.temps}")
        if self.examen:
            self._pedir_produccion(p)
        self.p(f"Producción: {p.texto}")
        if hijos:
            attr_lex = {"id": "lexema", "num": "lexema", "relop": "op"}
            for orig, h in zip(p.orig, hijos):
                if h.terminal:
                    atrs = f"{attr_lex[h.nombre]} = {h.lexema}" if h.nombre in attr_lex else ""
                else:
                    atrs = ", ".join(f"{k} = {fmt_v(v)}" for k, v in h.attrs.items())
                self.p(f"     {orig:<5} {atrs}")
        else:
            self.p("     (producción vacía: no hay símbolos del lado derecho)")
        acs = self.acciones[p.num]
        if not acs:
            self.p("   (esta producción no tiene acciones)")
            return
        if self.auto_copias and all(a.es_copia for a in acs):
            self.p("   Regla de copia, se aplica sola:  " + "; ".join(a.texto for a in acs))
            for _ in pasos:
                pass
            return
        for k, paso in enumerate(pasos, 1):
            self._preguntar(paso, k, len(acs))

    def _pedir_produccion(self, p):
        fallos = 0
        while True:
            resp = self.leer("¿Qué producción se reduce ahora? (número o texto)> ").strip()
            if resp.lower() in ("salir", "exit", "quit"):
                raise Salir()
            if resp.lower() in ("gramatica", "gramática"):
                self._ver_gramatica()
                continue
            if resp.lower() == "pila":
                self._ver_pila()
                continue
            ok = (resp.isdigit() and int(resp) == p.num) or (resp and normalizar(resp) == p.clave)
            if ok:
                self.p("   ✓ Correcto")
                return
            fallos += 1
            if resp.lower() == "ver" or (self.intentos and fallos >= self.intentos):
                self.p(f"   → Se reduce: {p.num}. {p.texto}")
                return
            pistas = ["El lado derecho de la producción debe coincidir con los últimos símbolos de la pila.",
                      f"Hay que reducir un lado derecho de {len(p.der)} símbolo(s); la cabeza es «{p.izq}»."]
            self.p("   ✗ No es la reducción que corresponde ahora. " + pistas[min(fallos, 2) - 1])

    # ---- una acción semántica -----------------------------------------------------------
    def _prompt(self, paso):
        if paso.tipo == "emit":
            return "  Instrucción TAC" + ("" if self.examen else f" {paso.num}") + "> "
        if paso.tipo == "backpatch":
            return "  Instrucciones completadas (n: texto; separadas con «;», «-» si ninguna)> "
        if isinstance(paso.esperado, list):
            return f"  {paso.objetivo} (lista, ej. {{100, 102}} o {{}})> "
        return f"  {paso.objetivo}> "

    def _pistas(self, paso):
        ac = paso.accion
        conceptual = " ".join(([ac.ayuda] if ac.ayuda else []) + [AYUDA_FUNC[f] for f in _funciones(ac.nodo)])
        ops = "; ".join(f"{t} = {fmt_v(v)}" for t, v in paso.operandos)
        return [conceptual or "Evalúa la acción con los valores que ves en la pila.",
                ("Valores que intervienen: " + ops) if ops else "En esta acción no intervienen atributos de la pila."]

    def _revelar(self, paso):
        ops = "; ".join(f"{t} = {fmt_v(v)}" for t, v in paso.operandos)
        if ops:
            self.p(f"   Valores que intervienen: {ops}")
        self.p(f"   → Respuesta: {fmt_paso(paso)}")

    def _preguntar(self, paso, k, total):
        self.p(f"\n  Acción {k}/{total}:  {paso.accion.texto.split('#')[0].strip()}")
        prompt = self._prompt(paso)
        if self.demo:
            self.p(f"{prompt}{fmt_paso(paso)}")
            return
        self.stats["total"] += 1
        pistas, usadas, errores = self._pistas(paso), 0, 0
        while True:
            resp = self.leer(prompt).strip()
            low = resp.lower()
            if low in ("salir", "exit", "quit"):
                raise Salir()
            if low == "pila":
                self._ver_pila()
            elif low in ("codigo", "código"):
                self._ver_codigo()
            elif low in ("gramatica", "gramática"):
                self._ver_gramatica()
            elif low == "?":
                if usadas < len(pistas):
                    self.p("   Pista: " + pistas[usadas])
                    usadas += 1
                else:
                    self.p("   (no hay más pistas; escribe «ver» para ver la respuesta)")
            elif low == "ver":
                self._revelar(paso)
                self.stats["reveladas"] += 1
                return
            elif not resp:
                self.p("   (escribe tu respuesta; «?» pide una pista, «ver» muestra la solución)")
            else:
                ok, diag = comparar(paso, resp)
                if ok:
                    self.p("   ✓ Correcto")
                    self.stats["ayuda" if (errores or usadas) else "bien"] += 1
                    return
                errores += 1
                self.p(f"   ✗ No coincide. {diag}")
                if self.intentos and errores >= self.intentos:
                    self.p("   Se agotaron los intentos; sigamos con la respuesta correcta:")
                    self._revelar(paso)
                    self.stats["reveladas"] += 1
                    return
                if usadas < len(pistas):
                    self.p("   Pista: " + pistas[usadas])
                    usadas += 1

    # ---- consultas ----------------------------------------------------------------------
    def _ver_pila(self):
        an = self.an
        self.p("   Pila (de la base al tope):")
        for s in an.simbolos:
            atrs = f"lexema = {s.lexema}" if s.terminal and s.nombre in ("id", "num", "relop") else \
                ", ".join(f"{k} = {fmt_v(v)}" for k, v in s.attrs.items())
            self.p(f"     {s.nombre:<6} {atrs}")

    def _ver_codigo(self):
        maq = self.an.maq
        self.p("   Código emitido hasta ahora (_ = destino pendiente):")
        for n in sorted(maq.codigo):
            self.p(f"     {n}: {maq.codigo[n]}")
        self.p(f"     siguiente instrucción: {maq.sig}")

    def _ver_gramatica(self):
        self.p("   Producciones:")
        for p in self.g.prods[1:]:
            self.p(f"     {p.num:>2}. {p.texto}")

    def _final(self):
        maq = self.an.maq
        self.p("\n" + "═" * 72)
        self.p("Código de tres direcciones final:")
        for n in sorted(maq.codigo):
            self.p(f"  {n}: {maq.codigo[n]}")
        self.p(f"  {maq.sig}: (salida)")
        if not self.demo and self.stats["total"]:
            s = self.stats
            self.p(f"\nResumen: {s['total']} acciones — {s['bien']} correctas a la primera, "
                   f"{s['ayuda']} con pistas o reintentos, {s['reveladas']} reveladas.")


# ---------------------------------------------------------------------------------------------
def cargar(ruta_gram, ruta_acc):
    g = Gramatica(open(ruta_gram, encoding="utf-8").read())
    tabla = TablaSLR(g)
    acciones = cargar_acciones(open(ruta_acc, encoding="utf-8").read(), g)
    return tabla, acciones


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Tutor de traza manual a código de tres direcciones")
    ap.add_argument("-g", "--gramatica", default=os.path.join(AQUI, "gramatica.txt"))
    ap.add_argument("-a", "--acciones", default=os.path.join(AQUI, "acciones.sdt"))
    ap.add_argument("-d", "--decl", action="append", default=[], help='ej. "A: int[10][20]; V: int[10]"')
    ap.add_argument("-c", "--codigo", help="código fuente del ejercicio")
    ap.add_argument("-f", "--archivo", help="archivo con el código fuente del ejercicio")
    ap.add_argument("--inicio", type=int, default=100, help="número de la primera instrucción (100)")
    ap.add_argument("--intentos", type=int, default=4, help="errores antes de revelar la respuesta (0 = nunca)")
    ap.add_argument("--examen", action="store_true", help="el alumno identifica la producción; sin ayudas de estado")
    ap.add_argument("--auto-copias", action="store_true", help="aplica solas las reglas de copia (E.place = T.place)")
    ap.add_argument("--demo", action="store_true", help="muestra la traza resuelta, sin preguntar")
    ap.add_argument("--info", action="store_true", help="muestra datos de la gramática y los conflictos resueltos")
    ap.add_argument("--sin-eco", action="store_true", help="si ves doble lo que tecleas, desactiva el eco manual")
    a = ap.parse_args(argv)
    global ECO_MANUAL
    if a.sin_eco:
        ECO_MANUAL = False
    try:
        tabla, acciones = cargar(a.gramatica, a.acciones)
    except (ErrorGramatica, OSError) as e:
        print(f"✗ {e}")
        return 1
    if a.info:
        print(f"{len(tabla.g.prods) - 1} producciones, {len(tabla.estados)} estados SLR(1).")
        print("Terminales:", " ".join(tabla.g.terminales))
        print("Conflictos resueltos automáticamente:")
        for av in tabla.avisos:
            print("  ", av)
        return 0
    codigo = a.codigo or (open(a.archivo, encoding="utf-8").read() if a.archivo else None)
    interactivo = codigo is None
    decl_txt = "; ".join(a.decl)
    try:
        while True:
            if codigo is None:
                lineas = []
                print("Captura el código fuente (línea vacía para terminar; vacío para salir):")
                while True:
                    l = leer_consola("fuente> ")
                    if not l.strip():
                        break
                    lineas.append(l)
                if not lineas:
                    return 0
                codigo = " ".join(lineas)
            if "[" in codigo and not decl_txt:
                decl_txt = leer_consola("Declaraciones de arreglos (ej. A: int[10][20]; V: int[10])> ")
            try:
                decls = parsear_declaraciones(decl_txt)
                Tutor(tabla, acciones, decls, a.inicio, a.examen, a.auto_copias, a.intentos, a.demo).sesion(
                    " ".join(codigo.split()))
            except (ErrorLexico, ErrorSintactico, ErrorSemantico) as e:
                print(f"✗ {e}")
                if not interactivo:
                    return 1
            if not interactivo:
                return 0
            codigo = None
    except (Salir, EOFError, KeyboardInterrupt):
        print("\nSesión terminada.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
