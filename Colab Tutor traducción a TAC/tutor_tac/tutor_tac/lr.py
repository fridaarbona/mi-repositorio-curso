"""Gramática, analizador léxico y tabla SLR(1) del tutor de código de tres direcciones."""
import re
from collections import Counter, namedtuple

SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
EPS = {"ε", "eps", "epsilon"}
PALABRAS = {"if", "else", "while", "repeat", "until", "and", "or", "not", "true", "false"}

Token = namedtuple("Token", "tipo lexema pos")


class ErrorGramatica(Exception):
    pass


class ErrorLexico(Exception):
    pass


class ErrorSintactico(Exception):
    pass


def normalizar(texto):
    """Producción en forma canónica: subíndices ASCII, flecha única, espacios simples, ε unificada."""
    t = texto.translate(SUB).replace("->", "→").replace("→", " → ")
    return " ".join("ε" if x in EPS else x for x in t.split())


class Produccion:
    def __init__(self, num, izq, simbolos, precs):
        self.num = num
        self.izq = izq
        self.orig = list(simbolos)                                   # como se escribieron (₁, ₂…)
        self.escritos = [s.translate(SUB) for s in simbolos]          # E₁ → E1
        self.der = [re.sub(r"\d+$", "", s) for s in self.escritos]    # E1 → E
        self.texto = f"{izq} → {' '.join(simbolos) if simbolos else 'ε'}"
        self.clave = normalizar(self.texto)
        self.prec = next((precs[s] for s in reversed(self.der) if s in precs), None)

    def nombres(self):
        """Nombre con el que cada símbolo se cita en las acciones → posición (-1 = cabeza)."""
        m = {self.izq: -1}
        cuenta = Counter(self.der)
        vistos = Counter()
        for i, (esc, base) in enumerate(zip(self.escritos, self.der)):
            vistos[base] += 1
            nombre = esc
            if esc == base and base == self.izq:          # E → E + T sin subíndice: la derecha es E1
                nombre = f"{base}{vistos[base]}"
            if nombre.isidentifier() and nombre in m:
                raise ErrorGramatica(f"«{self.texto}»: el símbolo «{nombre}» se repite; usa subíndices")
            m[nombre] = i
            if nombre != base and cuenta[base] == 1 and base not in m:
                m[base] = i                                # alias sin subíndice si es único
        return m


class Gramatica:
    def __init__(self, texto):
        self.precs = {}
        crudas = self._leer(texto)
        if not crudas:
            raise ErrorGramatica("la gramática está vacía")
        izqs = [i for i, _ in crudas]
        self.no_terminales = list(dict.fromkeys(izqs))
        self.inicial = izqs[0]
        self.prods = [Produccion(0, "S'", [self.inicial], self.precs)]
        claves = {}
        for izq, simbolos in crudas:
            p = Produccion(len(self.prods), izq, simbolos, self.precs)
            if p.clave in claves:
                raise ErrorGramatica(f"producción repetida: «{p.texto}» (¿quisiste escribir otro operador?)")
            claves[p.clave] = p
            self.prods.append(p)
        nts = set(self.no_terminales)
        self.terminales = list(dict.fromkeys(s for p in self.prods[1:] for s in p.der if s not in nts))
        for p in self.prods[1:]:
            p.nombres()                                      # valida subíndices

    def _leer(self, texto):
        crudas, izq, nivel = [], None, 0
        for n, linea in enumerate(texto.splitlines(), 1):
            linea = linea.split("#", 1)[0].strip()
            if not linea:
                continue
            if linea.startswith("%"):
                partes = linea.split()
                if partes[0] not in ("%left", "%right", "%nonassoc"):
                    raise ErrorGramatica(f"gramática, línea {n}: directiva desconocida «{partes[0]}»")
                nivel += 1
                for t in partes[1:]:
                    self.precs[t] = (nivel, partes[0][1:])
                continue
            if linea.startswith("|"):
                if izq is None:
                    raise ErrorGramatica(f"gramática, línea {n}: «|» sin producción previa")
                cuerpo = linea[1:]
            else:
                m = re.match(r"^([^\s→\-]+)\s*(?:→|->)\s*(.*)$", linea)
                if not m:
                    raise ErrorGramatica(f"gramática, línea {n}: se esperaba «A → …»")
                izq, cuerpo = m.group(1), m.group(2)
            for alt in cuerpo.split("|"):
                simbolos = alt.split()
                if len(simbolos) == 1 and simbolos[0] in EPS:
                    simbolos = []
                crudas.append((izq, simbolos))
        return crudas


class TablaSLR:
    def __init__(self, g):
        self.g = g
        self.avisos = []          # conflictos resueltos automáticamente
        self.accion, self.ir_a = {}, {}
        self.nts = set(g.no_terminales) | {"S'"}
        self.terms = set(g.terminales) | {"$"}
        self._conjuntos()
        self._automata()
        self._tabla()

    # ---- primeros y siguientes -------------------------------------------------
    def _primeros_de(self, simbolos):
        res = set()
        for s in simbolos:
            res |= self.primero[s] if s in self.nts else {s}
            if s not in self.anulable:
                return res, False
        return res, True

    def _conjuntos(self):
        prods = self.g.prods
        self.anulable = set()
        cambio = True
        while cambio:
            cambio = False
            for p in prods:
                if p.izq not in self.anulable and all(s in self.anulable for s in p.der):
                    self.anulable.add(p.izq)
                    cambio = True
        self.primero = {a: set() for a in self.nts}
        cambio = True
        while cambio:
            cambio = False
            for p in prods:
                f, _ = self._primeros_de(p.der)
                if not f <= self.primero[p.izq]:
                    self.primero[p.izq] |= f
                    cambio = True
        self.siguiente = {a: set() for a in self.nts}
        self.siguiente["S'"].add("$")
        cambio = True
        while cambio:
            cambio = False
            for p in prods:
                for i, s in enumerate(p.der):
                    if s not in self.nts:
                        continue
                    f, todo = self._primeros_de(p.der[i + 1:])
                    if todo:
                        f = f | self.siguiente[p.izq]
                    if not f <= self.siguiente[s]:
                        self.siguiente[s] |= f
                        cambio = True

    # ---- autómata LR(0) ---------------------------------------------------------
    def _cierre(self, items):
        prods = self.g.prods
        res, pila = set(items), list(items)
        while pila:
            p, d = pila.pop()
            der = prods[p].der
            if d < len(der) and der[d] in self.nts:
                for q in prods:
                    if q.izq == der[d] and (q.num, 0) not in res:
                        res.add((q.num, 0))
                        pila.append((q.num, 0))
        return frozenset(res)

    def _automata(self):
        prods = self.g.prods
        inicio = self._cierre({(0, 0)})
        self.estados, indice, self.trans = [inicio], {inicio: 0}, {}
        i = 0
        while i < len(self.estados):
            its = self.estados[i]
            for s in dict.fromkeys(prods[p].der[d] for p, d in sorted(its) if d < len(prods[p].der)):
                nuevo = self._cierre({(p, d + 1) for p, d in its if d < len(prods[p].der) and prods[p].der[d] == s})
                if nuevo not in indice:
                    indice[nuevo] = len(self.estados)
                    self.estados.append(nuevo)
                self.trans[(i, s)] = indice[nuevo]
            i += 1

    # ---- tabla de acciones ------------------------------------------------------
    def _poner(self, st, t, nueva):
        previa = self.accion.get((st, t))
        if previa is None or previa == nueva:
            self.accion[(st, t)] = nueva
            return
        prods = self.g.prods
        if previa[0] == "r" and nueva[0] == "r":
            a, b = prods[previa[1]], prods[nueva[1]]
            gana = previa if (len(a.der), a.num) <= (len(b.der), b.num) else nueva
            self.avisos.append(f"estado {st}, «{t}»: reducir/reducir entre «{a.texto}» y «{b.texto}» → "
                               f"se reduce «{prods[gana[1]].texto}» (la más corta)")
        else:
            sh = previa if previa[0] == "s" else nueva
            rd = nueva if previa[0] == "s" else previa
            p, tp = prods[rd[1]], self.g.precs.get(t)
            if p.prec and tp:
                if p.prec[0] > tp[0] or (p.prec[0] == tp[0] and tp[1] == "left"):
                    gana, motivo = rd, "reducir (precedencia)"
                elif p.prec[0] < tp[0] or tp[1] == "right":
                    gana, motivo = sh, "desplazar (precedencia)"
                else:
                    del self.accion[(st, t)]
                    return
            else:
                gana, motivo = sh, "desplazar (por omisión)"
            self.avisos.append(f"estado {st}, «{t}»: desplazar/reducir con «{p.texto}» → {motivo}")
        self.accion[(st, t)] = gana

    def _tabla(self):
        prods = self.g.prods
        for i, its in enumerate(self.estados):
            for p, d in sorted(its):
                pr = prods[p]
                if d < len(pr.der):
                    s = pr.der[d]
                    if s in self.terms:
                        self._poner(i, s, ("s", self.trans[(i, s)]))
                elif p == 0:
                    self._poner(i, "$", ("acc",))
                else:
                    for t in sorted(self.siguiente[pr.izq]):
                        self._poner(i, t, ("r", p))
        self.ir_a = {k: v for k, v in self.trans.items() if k[1] in self.nts}

    def esperados(self, estado):
        return sorted(t for (s, t) in self.accion if s == estado)


# ---- análisis léxico ---------------------------------------------------------------
_PAT = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<id>[A-Za-z_]\w*)|(?P<rel><=|>=|==|!=|<>|<|>)"
                  r"|(?P<log>&&|\|\|)|(?P<p>[()\[\]{}=;+\-*/!]))")


def tokenizar(texto, terminales):
    out, pos, texto = [], 0, texto.rstrip()
    while pos < len(texto):
        m = _PAT.match(texto, pos)
        if not m:
            k = pos + len(texto[pos:]) - len(texto[pos:].lstrip())
            raise ErrorLexico(f"carácter no reconocido «{texto[k]}» en la posición {k + 1}")
        g = m.lastgroup
        lex = m.group(g)
        if g == "num":
            tipo = "num"
        elif g == "id":
            tipo = lex if lex in PALABRAS else "id"
        elif g == "rel":
            tipo = "relop"
        elif g == "log":
            tipo = "and" if lex == "&&" else "or"
        else:
            tipo = "not" if lex == "!" else lex
        if tipo not in terminales:
            raise ErrorLexico(f"«{lex}» no forma parte del lenguaje (posición {m.start(g) + 1})")
        out.append(Token(tipo, lex, m.start(g) + 1))
        pos = m.end()
    out.append(Token("$", "$", len(texto) + 1))
    return out
