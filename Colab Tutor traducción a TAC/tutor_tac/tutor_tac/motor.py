"""Motor semántico del tutor: símbolos, acciones del SDT, máquina de código y analizador guiado."""
import ast
import re

from lr import ErrorGramatica, ErrorSintactico, SUB, normalizar


class ErrorSemantico(Exception):
    pass


ANCHOS = {"int": 4, "float": 8, "char": 1, "bool": 1}


class Arreglo:
    def __init__(self, nombre, tipo, dims):
        self.nombre, self.tipo, self.dims = nombre, tipo, dims
        self.ancho = ANCHOS[tipo]


def parsear_declaraciones(texto):
    """'A: int[10][20]; V: int[10]' → {'A': Arreglo, 'V': Arreglo}"""
    decls = {}
    for trozo in re.split(r"[;\n]", texto or ""):
        if not trozo.strip():
            continue
        m = re.fullmatch(r"\s*(\w+)\s*:\s*(\w+)\s*((?:\[\s*\d+\s*\]\s*)+)", trozo)
        if not m or m.group(2) not in ANCHOS:
            raise ErrorSemantico(f"declaración inválida «{trozo.strip()}» (ejemplo: A: int[10][20]; "
                                 f"tipos: {', '.join(ANCHOS)})")
        dims = [int(x) for x in re.findall(r"\d+", m.group(3))]
        decls[m.group(1)] = Arreglo(m.group(1), m.group(2), dims)
    return decls


# ---------------------------------------------------------------------------------------------
class Simbolo:
    def __init__(self, nombre, terminal=False, lexema=None):
        self.nombre, self.terminal, self.lexema = nombre, terminal, lexema
        self.attrs = {}


class Ref:
    """Símbolo visible desde las acciones: Ref.atributo se resuelve con valor()."""
    def __init__(self, simbolo):
        self.s = simbolo

    def valor(self, atributo):
        s = self.s
        if s.terminal:
            return s.lexema
        if atributo not in s.attrs:
            raise ErrorSemantico(f"{s.nombre}.{atributo} todavía no tiene valor")
        return s.attrs[atributo]


class Accion:
    def __init__(self, texto, ayuda, nodo):
        self.texto, self.ayuda, self.nodo = texto, ayuda, nodo

    @property
    def es_copia(self):
        n = self.nodo
        return (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Attribute)
                and isinstance(n.value, ast.Attribute))


class PasoAccion:
    """Una acción ya evaluada: lo que el alumno debe responder (esperado) y los datos para ayudarle."""
    def __init__(self, accion, tipo, objetivo, esperado, operandos, num=None):
        self.accion, self.tipo, self.objetivo = accion, tipo, objetivo
        self.esperado, self.operandos, self.num = esperado, operandos, num


def cargar_acciones(texto, g):
    por_clave = {p.clave: p for p in g.prods[1:]}
    acciones = {p.num: [] for p in g.prods[1:]}
    actual, vistas = None, set()
    for n, linea in enumerate(texto.splitlines(), 1):
        if not linea.strip() or linea.lstrip().startswith("#"):
            continue
        if not linea[0].isspace():
            clave = normalizar(linea.split("#", 1)[0])
            if clave not in por_clave:
                raise ErrorGramatica(f"acciones, línea {n}: la producción «{linea.strip()}» no existe en la gramática")
            actual = por_clave[clave]
            vistas.add(clave)
            continue
        codigo, _, ayuda = linea.partition("#")
        codigo = codigo.strip()
        if codigo:
            acciones[actual.num].append(_compilar(codigo, ayuda.strip(), actual, n))
    faltan = [p.texto for p in g.prods[1:] if p.clave not in vistas]
    if faltan:
        raise ErrorGramatica("faltan en el archivo de acciones: " + "; ".join(faltan))
    return acciones


def _compilar(codigo, ayuda, prod, n):
    try:
        cuerpo = ast.parse(codigo.translate(SUB)).body
    except SyntaxError:
        raise ErrorGramatica(f"acciones, línea {n}: sintaxis inválida en «{codigo}»")
    nodo = cuerpo[0] if len(cuerpo) == 1 else None
    asigna = (isinstance(nodo, ast.Assign) and len(nodo.targets) == 1
              and isinstance(nodo.targets[0], (ast.Attribute, ast.Name)))
    llama = (isinstance(nodo, ast.Expr) and isinstance(nodo.value, ast.Call)
             and isinstance(nodo.value.func, ast.Name) and nodo.value.func.id in ("emit", "backpatch"))
    if not (asigna or llama):
        raise ErrorGramatica(f"acciones, línea {n}: solo se permiten asignaciones, emit(...) y backpatch(...)")
    nombres = prod.nombres()
    for sub in ast.walk(nodo):
        if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id not in nombres:
            raise ErrorGramatica(f"acciones, línea {n}: «{sub.value.id}» no aparece en «{prod.texto}»")
    return Accion(codigo, ayuda, nodo)


# ---------------------------------------------------------------------------------------------
class Maquina:
    """Estado de la traducción: código emitido, contador de instrucciones y de temporales."""
    def __init__(self, decls, inicio=100):
        self.decls, self.sig, self.temps, self.codigo = decls, inicio, 0, {}
        self._tr = []

    # funciones disponibles en las acciones
    def f_makelist(self, i):
        return [self._entero(i)]

    def f_vacia(self):
        return []

    def f_merge(self, *listas):
        res = []
        for l in listas:
            if not isinstance(l, list):
                raise ErrorSemantico("merge espera listas")
            res += [x for x in l if x not in res]
        return res

    def f_newtemp(self):
        self._tr.append(("temporales creados hasta ahora", self.temps))
        self.temps += 1
        return f"t{self.temps}"

    def f_dir_base(self, a):
        return f"dir_base({self._arr(a).nombre})"

    def f_ancho(self, a):
        return self._arr(a).ancho

    def f_tam_dim(self, a, k):
        arr = self._arr(a)
        if not isinstance(k, int) or not 1 <= k <= len(arr.dims):
            raise ErrorSemantico(f"«{a}» tiene {len(arr.dims)} dimensión(es); se usaron {k} subíndices")
        return arr.dims[k - 1]

    def _arr(self, nombre):
        if nombre not in self.decls:
            raise ErrorSemantico(f"el arreglo «{nombre}» no está declarado")
        return self.decls[nombre]

    @staticmethod
    def _entero(v):
        if isinstance(v, bool) or not isinstance(v, int):
            raise ErrorSemantico(f"se esperaba un entero y se obtuvo «{v}»")
        return v

    def _eval(self, nodo, ns, loc, tr):
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, str)) and not isinstance(nodo.value, bool):
            return nodo.value
        if isinstance(nodo, ast.Name):
            n = nodo.id
            if n == "nextinstr":
                tr.append(("nextinstr", self.sig))
                return self.sig
            if n == "_":
                return "_"
            if n in loc:
                tr.append((n, loc[n]))
                return loc[n]
            if n in ns:
                return Ref(ns[n])
            raise ErrorSemantico(f"nombre desconocido «{n}»")
        if isinstance(nodo, ast.Attribute):
            base = self._eval(nodo.value, ns, loc, tr)
            if not isinstance(base, Ref):
                raise ErrorSemantico(f"«{ast.unparse(nodo)}» no es un atributo válido")
            v = base.valor(nodo.attr)
            tr.append((ast.unparse(nodo), v))
            return v
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
            f = getattr(self, "f_" + nodo.func.id, None)
            if f is None:
                raise ErrorSemantico(f"función desconocida «{nodo.func.id}»")
            return f(*[self._eval(a, ns, loc, tr) for a in nodo.args])
        if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, (ast.Add, ast.Sub, ast.Mult)):
            a = self._entero(self._eval(nodo.left, ns, loc, tr))
            b = self._entero(self._eval(nodo.right, ns, loc, tr))
            return a + b if isinstance(nodo.op, ast.Add) else a - b if isinstance(nodo.op, ast.Sub) else a * b
        raise ErrorSemantico(f"expresión no permitida: «{ast.unparse(nodo)}»")

    @staticmethod
    def _sin_repetir(tr):
        vistos, res = set(), []
        for t, v in tr:
            if t not in vistos:
                vistos.add(t)
                res.append((t, v))
        return res

    def _paso(self, ac, ns, loc):
        nodo, tr = ac.nodo, []
        self._tr = tr
        if isinstance(nodo, ast.Assign):
            v = self._eval(nodo.value, ns, loc, tr)
            if isinstance(v, Ref):
                raise ErrorSemantico(f"a «{ast.unparse(nodo.value)}» le falta el atributo")
            t = nodo.targets[0]
            if isinstance(t, ast.Attribute):
                if ns[t.value.id].terminal:
                    raise ErrorSemantico(f"no se puede asignar un atributo a un terminal ({ast.unparse(t)})")
                ns[t.value.id].attrs[t.attr] = v
            else:
                loc[t.id] = v
            return PasoAccion(ac, "asig", ast.unparse(t), v, self._sin_repetir(tr))
        call = nodo.value
        args = [self._eval(a, ns, loc, tr) for a in call.args]
        if call.func.id == "emit":
            if any(isinstance(a, (Ref, list)) for a in args):
                raise ErrorSemantico(f"argumento inválido en «{ac.texto}»")
            linea = re.sub(r"\s+,", ",", " ".join(str(a) for a in args))
            num = self.sig
            self.codigo[num] = linea
            self.sig += 1
            return PasoAccion(ac, "emit", "emit", linea, self._sin_repetir(tr), num)
        if len(args) != 2 or not isinstance(args[0], list):
            raise ErrorSemantico(f"«{ac.texto}»: se esperaba backpatch(lista, destino)")
        destino = self._entero(args[1])
        res = []
        for i in args[0]:
            if i not in self.codigo:
                raise ErrorSemantico(f"la instrucción {i} no existe")
            toks = self.codigo[i].split()
            if toks[-1] != "_":
                raise ErrorSemantico(f"la instrucción {i} no tiene un salto pendiente de completar")
            toks[-1] = str(destino)
            self.codigo[i] = " ".join(toks)
            res.append((i, self.codigo[i]))
        res.sort()
        return PasoAccion(ac, "backpatch", "backpatch", res, self._sin_repetir(tr))

    def ejecutar(self, prod, hijos, cabeza, acciones):
        ns = {nombre: (cabeza if pos < 0 else hijos[pos]) for nombre, pos in prod.nombres().items()}
        loc = {}
        for ac in acciones:
            yield self._paso(ac, ns, loc)


# ---------------------------------------------------------------------------------------------
class Analizador:
    """Análisis LR dirigido por la tabla; entrega desplazamientos y reducciones en orden."""
    def __init__(self, tabla, acciones, decls, inicio=100):
        self.tabla, self.g, self.acciones = tabla, tabla.g, acciones
        self.decls, self.inicio = decls, inicio

    def iniciar(self, tokens):
        self.tokens, self.i = tokens, 0
        self.estados, self.simbolos = [0], []
        self.maq = Maquina(self.decls, self.inicio)

    def eventos(self):
        """Genera ('desplazar', tok, simbolo) y ('reducir', prod, hijos, tok, pasos).
        Tras un 'reducir' hay que consumir 'pasos' (las acciones) antes de pedir el siguiente evento."""
        t = self.tabla
        while True:
            st, tok = self.estados[-1], self.tokens[self.i]
            a = t.accion.get((st, tok.tipo))
            if a is None:
                esp = ", ".join(f"«{x}»" for x in t.esperados(st))
                visto = "el final de la entrada" if tok.tipo == "$" else f"«{tok.lexema}»"
                raise ErrorSintactico(f"error de sintaxis en la posición {tok.pos}: aparece {visto}; "
                                      f"se esperaba alguno de: {esp}")
            if a[0] == "s":
                sim = Simbolo(tok.tipo, True, tok.lexema)
                self.simbolos.append(sim)
                self.estados.append(a[1])
                self.i += 1
                yield ("desplazar", tok, sim)
            elif a[0] == "r":
                p = self.g.prods[a[1]]
                n = len(p.der)
                hijos = self.simbolos[len(self.simbolos) - n:] if n else []
                cabeza = Simbolo(p.izq)
                pasos = self.maq.ejecutar(p, hijos, cabeza, self.acciones[p.num])
                yield ("reducir", p, hijos, tok, pasos)
                for _ in pasos:                      # si el llamador no los consumió
                    pass
                if n:
                    del self.simbolos[-n:]
                    del self.estados[-n:]
                self.simbolos.append(cabeza)
                self.estados.append(t.ir_a[(self.estados[-1], p.izq)])
            else:
                return

    def correr_auto(self, tokens):
        """Ejecuta todo sin alumno; devuelve el número de reducciones."""
        self.iniciar(tokens)
        n = 0
        for ev in self.eventos():
            if ev[0] == "reducir":
                n += 1
                for _ in ev[4]:
                    pass
        return n
