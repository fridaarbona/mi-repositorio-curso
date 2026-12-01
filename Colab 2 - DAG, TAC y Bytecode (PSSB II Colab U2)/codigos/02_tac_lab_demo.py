from typing import List, Tuple, Union, Optional

# ------------------------------------------------------------------------------
# 1. REPRESENTACIÓN DE ESTRUCTURAS INTERNAS (CUÁDRUPLAS, TRIPLOS E INDIRECTOS)
# ------------------------------------------------------------------------------

class Quadruple:
    """Estructura de registro de 4 campos: (op, arg1, arg2, result)"""
    def __init__(self, op: str, arg1: str, arg2: Optional[str], result: str):
        self.op = op
        self.arg1 = arg1
        self.arg2 = arg2 if arg2 is not None else "-"
        self.result = result

    def __repr__(self):
        return f"({self.op:<8}, {self.arg1:<6}, {self.arg2:<6}, {self.result:<6})"

class Triple:
    """Estructura de registro de 3 campos: (op, arg1, arg2)"""
    def __init__(self, op: str, arg1: str, arg2: Optional[str]):
        self.op = op
        self.arg1 = arg1
        self.arg2 = arg2 if arg2 is not None else "-"

    def __repr__(self):
        return f"({self.op:<8}, {self.arg1:<8}, {self.arg2:<8})"

# ------------------------------------------------------------------------------
# 2. GENERADOR DE CÓDIGO INTERMEDIO (TAC GENERATOR)
# ------------------------------------------------------------------------------

class TACCodeGenerator:
    """
    Toma una secuencia de operaciones sintácticas y genera simultáneamente
    sus representaciones internas en Cuádruplas, Triplos y Triplos Indirectos.
    """
    def __init__(self):
        self.quads: List[Quadruple] = []
        self.triples: List[Triple] = []
        self.indirect_pointers: List[int] = []  # Vector de punteros para Triplos Indirectos
        self.temp_counter = 0

    def new_temp(self) -> str:
        self.temp_counter += 1
        return f"t{self.temp_counter}"

    def emit_quad(self, op: str, arg1: str, arg2: Optional[str], result: str):
        quad = Quadruple(op, arg1, arg2, result)
        self.quads.append(quad)

    def emit_triple(self, op: str, arg1: str, arg2: Optional[str]) -> str:
        idx = len(self.triples)
        triple = Triple(op, arg1, arg2)
        self.triples.append(triple)
        self.indirect_pointers.append(idx)
        return f"({idx})"  # Retorna la referencia entre paréntesis (i)

    def print_quadruples_table(self):
        print("\n=================================================================")
        print("                TABLA DE CUÁDRUPLAS (QUADRUPLES)")
        print("=================================================================")
        print(f"{'Índice':<8} | {'op':<8} | {'arg1':<6} | {'arg2':<6} | {'resultado':<8}")
        print("-" * 65)
        for idx, q in enumerate(self.quads):
            print(f" ({idx})    | {q.op:<8} | {q.arg1:<6} | {q.arg2:<6} | {q.result:<8}")
        print("=================================================================\n")

    def print_triples_table(self):
        print("=================================================================")
        print("                  TABLA DE TRIPLOS (TRIPLES)")
        print("=================================================================")
        print(f"{'Índice':<8} | {'op':<8} | {'arg1':<8} | {'arg2':<8}")
        print("-" * 65)
        for idx, t in enumerate(self.triples):
            print(f" ({idx})    | {t.op:<8} | {t.arg1:<8} | {t.arg2:<8}")
        print("=================================================================\n")

    def print_indirect_triples_table(self):
        print("=================================================================")
        print("        TABLA DE TRIPLOS INDIRECTOS (INDIRECT TRIPLES)")
        print("=================================================================")
        print(f"{'Orden Execution':<18} | {'Puntero a Triplo':<20} | {'Contenido del Triplo'}")
        print("-" * 65)
        for exec_order, triple_idx in enumerate(self.indirect_pointers):
            t = self.triples[triple_idx]
            print(f"  Instrucción [{exec_order}]   --->   Puntero a Triplo ({triple_idx}) | {t}")
        print("=================================================================\n")

# ------------------------------------------------------------------------------
# 3. DEMOSTRACIÓN DEL LABORATORIO: COMPILANDO `a = -b * (c + d)`
# ------------------------------------------------------------------------------

def run_tac_lab_demo():
    print("=================================================================")
    print("    LABORATORIO COLAB: GENERACIÓN DE ESTRUCTURAS TAC (MÓDULO 2.2.1)")
    print("    Expresión Fuente C/Java: a = -b * (c + d)")
    print("=================================================================\n")

    gen = TACCodeGenerator()

    # Paso 1: Menos Unario a 'b' -> t1 = -b / Triplo (0)
    t1 = gen.new_temp()
    gen.emit_quad("uminus", "b", None, t1)
    r0 = gen.emit_triple("uminus", "b", None)

    # Paso 2: Suma de 'c' + 'd' -> t2 = c + d / Triplo (1)
    t2 = gen.new_temp()
    gen.emit_quad("+", "c", "d", t2)
    r1 = gen.emit_triple("+", "c", "d")

    # Paso 3: Multiplicación de los resultados parciales -> t3 = t1 * t2 / Triplo (2)
    t3 = gen.new_temp()
    gen.emit_quad("*", t1, t2, t3)
    r2 = gen.emit_triple("*", r0, r1)

    # Paso 4: Asignación a la variable 'a' -> a = t3 / Triplo (3)
    gen.emit_quad("=", t3, None, "a")
    gen.emit_triple("=", r2, "a")

    # Imprimir tablas resultantes
    gen.print_quadruples_table()
    gen.print_triples_table()
    gen.print_indirect_triples_table()

    # Simulación de Reordenamiento en Triplos Indirectos (Optimización)
    print(">>> SIMULACIÓN DE OPTIMIZACIÓN EN TRIPLOS INDIRECTOS:")
    print("    Si se permuta el orden de ejecución sin alterar la tabla física de triplos:")
    # Intercambiamos orden de ejecución por ejemplo: ejecutar suma primero
    gen.indirect_pointers = [1, 0, 2, 3]
    print("    Nuevo orden de ejecución en arreglo 'Instrucciones': [1, 0, 2, 3]")
    gen.print_indirect_triples_table()

# Ejecutar la simulación
if __name__ == "__main__":
    run_tac_lab_demo()