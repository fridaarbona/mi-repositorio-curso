from typing import Dict, Tuple, Union, Optional  

# ------------------------------------------------------------------------------
# 1. DEFINICIÓN DE ESTRUCTURAS DE DATOS PARA DAG Y AST
# ------------------------------------------------------------------------------

class DAGNode:
    """Representa un nodo único dentro del Grafo Dirigido Acíclico (DAG)."""
    def __init__(self, value_number: int, op: str,
                 left: Optional[int] = None, right: Optional[int] = None):
        self.value_number = value_number  # Índice entero único (# de Valor)
        self.op = op                      # Operador o tipo de hoja ("ID", "CONST", "+", "*", "-")
        self.left = left                  # # de valor del hijo izquierdo
        self.right = right                # # de valor del hijo derecho
        self.parents_count = 0            # Contador de referencias/padres para métricas

    def is_leaf(self) -> bool:
        return self.left is None and self.right is None

    def signature(self) -> Tuple:
        """Devuelve la tupla de firma única utilizada para búsquedas en la Tabla Hash."""
        return (self.op, self.left, self.right)

    def __repr__(self):
        if self.is_leaf():
            return f"Node #{self.value_number}: Leaf({self.op})"
        return f"Node #{self.value_number}: Op('{self.op}', Left=# {self.left}, Right=# {self.right})"

# ------------------------------------------------------------------------------
# 2. ALGORITMO DEL NÚMERO DE VALOR (VALUE-NUMBERING BUILDER)
# ------------------------------------------------------------------------------

class DAGBuilderValueNumbering:
    """
    Implementa el Algoritmo 6.3 de Aho et al. (Dragon Book) mediante
    una Tabla Hash de firmas para asegurar la compartición de nodos.
    """
    def __init__(self):
        self.nodes: Dict[int, DAGNode] = {}              # Mapa: Value_Number -> DAGNode
        self.hash_table: Dict[Tuple, int] = {}           # Tabla Hash: Signature -> Value_Number
        self.next_value_number = 1

    def get_or_create_leaf(self, leaf_type: str, lexeme: str) -> int:
        """Busca o crea un nodo hoja (ID o CONST) garantizando unicidad."""
        sig = (leaf_type, lexeme, None)
        if sig in self.hash_table:
            vn = self.hash_table[sig]
            self.nodes[vn].parents_count += 1
            return vn

        vn = self.next_value_number
        self.next_value_number += 1
        node = DAGNode(vn, f"{leaf_type}:{lexeme}")
        node.parents_count = 1

        self.nodes[vn] = node
        self.hash_table[sig] = vn
        return vn

    def get_or_create_op(self, op: str, left_vn: int, right_vn: int) -> int:
        """
        Busca o crea un nodo operador binario. Si la firma <op, izq, der>
        ya existe, reutiliza el número de valor previo (eliminando redundancia).
        """
        sig = (op, left_vn, right_vn)
        if sig in self.hash_table:
            vn = self.hash_table[sig]
            self.nodes[vn].parents_count += 1
            print(f"   [REUTILIZACIÓN DETECTADA] Firma {sig} ya existe -> Retorna Nodo #{vn}")
            return vn

        vn = self.next_value_number
        self.next_value_number += 1
        node = DAGNode(vn, op, left_vn, right_vn)
        node.parents_count = 1

        # Incrementar referencias en los hijos
        self.nodes[left_vn].parents_count += 1
        self.nodes[right_vn].parents_count += 1

        self.nodes[vn] = node
        self.hash_table[sig] = vn
        print(f"   [CREACIÓN DE NODO] Nueva Firma {sig} -> Asignado Nodo #{vn}")
        return vn

    def print_value_number_table(self):
        """Imprime la tabla completa de números de valor con la estructura del DAG."""
        print("\n=================================================================")
        print("    TABLA DE NÚMEROS DE VALOR (ESTRUCTURA DEL DAG COMPRIMIDO)")
        print("=================================================================")
        print(f"{'# Valor':<10} | {'Firma / Operación':<30} | {'Referencias (Padres)'}")
        print("-" * 65)
        for vn in sorted(self.nodes.keys()):
            node = self.nodes[vn]
            if node.is_leaf():
                desc = f"HOJA -> {node.op}"
            else:
                desc = f"OP('{node.op}') [Izq: #{node.left}, Der: #{node.right}]"
            print(f" #{vn:<8} | {desc:<30} | {node.parents_count}")
        print("=================================================================\n")

# ------------------------------------------------------------------------------
# 3. RECORRIDO DE ÁRBOLES Y CONVERSIÓN DE AST A DAG
# ------------------------------------------------------------------------------

class ASTSimpleNode:
    """Clase para representar un AST convencional (sin compartir nodos)."""
    def __init__(self, op: str, left=None, right=None):
        self.op = op
        self.left = left
        self.right = right

    def count_nodes(self) -> int:
        """Cuenta recursivamente el total de nodos en un AST no optimizado."""
        count = 1
        if self.left:
            count += self.left.count_nodes()
        if self.right:
            count += self.right.count_nodes()
        return count

def convert_ast_to_dag(ast_node: ASTSimpleNode, builder: DAGBuilderValueNumbering) -> int:
    """
    Recorre el AST en postorden y utiliza el DAGBuilder para
    construir el DAG comprimido equivalente.
    """
    if ast_node.left is None and ast_node.right is None:
        # Es una hoja: determinar si es ID o constante numérica
        if ast_node.op.isdigit():
            return builder.get_or_create_leaf("CONST", ast_node.op)
        else:
            return builder.get_or_create_leaf("ID", ast_node.op)

    # Recorrido Postorden: Primero procesar subárbol izquierdo y derecho
    left_vn = convert_ast_to_dag(ast_node.left, builder)
    right_vn = convert_ast_to_dag(ast_node.right, builder)

    # Procesar la raíz del subárbol actual
    return builder.get_or_create_op(ast_node.op, left_vn, right_vn)

# ------------------------------------------------------------------------------
# 4. EJECUCIÓN Y DEMOSTRACIÓN DEL LABORATORIO EN COLAB
# ------------------------------------------------------------------------------

def run_dag_lab_demo():
    print("=================================================================")
    print("   LABORATORIO COLAB: CONSTRUCCIÓN DE DAGs MEDIANTE VALUE-NUMBERING")
    print("   Expresión fuente: (a + b) * (a + b)")
    print("=================================================================\n")

    # Construcción manual del AST unmitigated (con nodos duplicados)
    # Subexpresión izquierda: (a + b)
    ast_left_sum = ASTSimpleNode("+", ASTSimpleNode("a"), ASTSimpleNode("b"))
    # Subexpresión derecha: (a + b) [Duplicada]
    ast_right_sum = ASTSimpleNode("+", ASTSimpleNode("a"), ASTSimpleNode("b"))
    # Raíz: multiplicación
    ast_root = ASTSimpleNode("*", ast_left_sum, ast_right_sum)

    total_ast_nodes = ast_root.count_nodes()
    print(f"1. Conteo de Nodos en AST Convencional (Sin compartir): {total_ast_nodes} nodos")
    print("   Estructura: [a, b, +, a, b, +, *]\n")

    print("2. Ejecutando Algoritmo de Value-Numbering en Postorden...")
    builder = DAGBuilderValueNumbering()
    root_vn = convert_ast_to_dag(ast_root, builder)

    # Mostrar la tabla de resultados
    builder.print_value_number_table()

    total_dag_nodes = len(builder.nodes)
    savings = ((total_ast_nodes - total_dag_nodes) / total_ast_nodes) * 100

    print("3. MÉTRICAS DE COMPRESIÓN Y EFICIENCIA:")
    print(f"   - Nodos en AST Original : {total_ast_nodes}")
    print(f"   - Nodos en DAG Resultante: {total_dag_nodes}")
    print(f"   - Reducción de Nodos     : {total_ast_nodes - total_dag_nodes} nodos ahorrados ({savings:.1f}%)")
    print(f"   - Raíz del DAG           : Nodo #{root_vn}")
    print("=================================================================")

# Ejecutar el laboratorio
if __name__ == "__main__":
    run_dag_lab_demo()
