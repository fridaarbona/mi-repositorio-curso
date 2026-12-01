import enum
from typing import List, Dict, Union, Any

# ------------------------------------------------------------------------------
# 1. DEFINICIÓN DEL REPERTORIO DE INSTRUCCIONES (BYTECODE OPCODES)
# ------------------------------------------------------------------------------

class OpCode(enum.Enum):
    PUSH_CONST = "PUSH_CONST"  # Empuja una constante numérica a la pila
    PUSH_VAR   = "PUSH_VAR"    # Empuja el valor de una variable a la pila
    POP_VAR    = "POP_VAR"     # Extrae la cima y la guarda en una variable
    ADD        = "ADD"         # Extrae 2 operandos, suma y empuja resultado
    SUB        = "SUB"         # Extrae 2 operandos, resta (izq - der) y empuja
    MULT       = "MULT"        # Extrae 2 operandos, multiplica y empuja
    DIV        = "DIV"         # Extrae 2 operandos, divide (izq / der) y empuja
    DUP        = "DUP"         # Duplica la cima de la pila
    SWAP       = "SWAP"        # Intercambia los dos elementos superiores
    PRINT      = "PRINT"       # Muestra y extrae el valor en la cima
    HALT       = "HALT"        # Detiene la ejecución de la VM

class Instruction:
    """Representa una instrucción binaria de Bytecode (OpCode + Operando Opcional)."""
    def __init__(self, opcode: OpCode, operand: Any = None):
        self.opcode = opcode
        self.operand = operand

    def __repr__(self):
        if self.operand is not None:
            return f"{self.opcode.value:<12} {self.operand}"
        return f"{self.opcode.value:<12}"

# ------------------------------------------------------------------------------
# 2. MOTOR DE LA MÁQUINA VIRTUAL DE PILA (STACK VM)
# ------------------------------------------------------------------------------

class StackVirtualMachine:
    """
    Simula el comportamiento de un entorno de ejecución basado en pila
    con memoria de variables, pila de operandos y puntero de instrucciones (IP).
    """
    def __init__(self):
        self.operand_stack: List[Union[int, float]] = []  # Pila de operandos LIFO
        self.memory: Dict[str, Union[int, float]] = {}    # Memoria principal de variables
        self.code: List[Instruction] = []                 # Arreglo lineal de bytecode
        self.ip: int = 0                                  # Instruction Pointer

    def load_code(self, code: List[Instruction]):
        self.code = code
        self.ip = 0
        self.operand_stack.clear()

    def step(self) -> bool:
        """Ejecuta un ciclo Fetch-Decode-Execute. Devuelve False al encontrar HALT."""
        if self.ip >= len(self.code):
            return False

        inst = self.code[self.ip]
        self.ip += 1

        # FETCH & DECODE
        op = inst.opcode
        arg = inst.operand

        # EXECUTE
        if op == OpCode.PUSH_CONST:
            self.operand_stack.append(arg)

        elif op == OpCode.PUSH_VAR:
            if arg not in self.memory:
                raise NameError(f"Error en tiempo de ejecución: Variable '{arg}' no inicializada.")
            self.operand_stack.append(self.memory[arg])

        elif op == OpCode.POP_VAR:
            if not self.operand_stack:
                raise IndexError("Stack Underflow al ejecutar POP_VAR.")
            val = self.operand_stack.pop()
            self.memory[arg] = val

        elif op in (OpCode.ADD, OpCode.SUB, OpCode.MULT, OpCode.DIV):
            if len(self.operand_stack) < 2:
                raise IndexError(f"Stack Underflow al ejecutar operación aritmética {op.value}.")
            b = self.operand_stack.pop()  # Operando derecho (cima)
            a = self.operand_stack.pop()  # Operando izquierdo
            
            if op == OpCode.ADD:
                res = a + b
            elif op == OpCode.SUB:
                res = a - b
            elif op == OpCode.MULT:
                res = a * b
            elif op == OpCode.DIV:
                if b == 0:
                    raise ZeroDivisionError("División por cero en tiempo de ejecución de la VM.")
                res = a / b
            self.operand_stack.append(res)

        elif op == OpCode.DUP:
            if not self.operand_stack:
                raise IndexError("Stack Underflow al ejecutar DUP.")
            self.operand_stack.append(self.operand_stack[-1])

        elif op == OpCode.SWAP:
            if len(self.operand_stack) < 2:
                raise IndexError("Stack Underflow al ejecutar SWAP.")
            self.operand_stack[-1], self.operand_stack[-2] = self.operand_stack[-2], self.operand_stack[-1]

        elif op == OpCode.PRINT:
            if not self.operand_stack:
                raise IndexError("Stack Underflow al ejecutar PRINT.")
            val = self.operand_stack.pop()
            print(f"    [SALIDA VM] => {val}")

        elif op == OpCode.HALT:
            return False

        return True

    def run_with_trace(self):
        """Ejecuta el programa completo mostrando la traza paso a paso."""
        print("\n=================================================================")
        print("         TRAZA DE EJECUCIÓN PASO A PASO EN LA MÁQUINA VIRTUAL")
        print("=================================================================")
        print(f"{'IP':<5} | {'Instrucción Emitida':<22} | {'Estado de la Pila (LIFO)'}")
        print("-" * 65)
        
        while self.ip < len(self.code):
            current_ip = self.ip
            inst_str = str(self.code[current_ip])
            running = self.step()
            stack_state = str(self.operand_stack)
            print(f" {current_ip:<4} | {inst_str:<22} | {stack_state}")
            if not running:
                break
        print("=================================================================\n")

# ------------------------------------------------------------------------------
# 3. DEMOSTRACIÓN DEL LABORATORIO: TRADUCCIÓN Y EJECUCIÓN DE EXPRESSIÓN
# ------------------------------------------------------------------------------

def run_bytecode_lab_demo():
    print("=================================================================")
    print("    LABORATORIO COLAB: COMPILACIÓN A BYTECODE Y EJECUCIÓN (MÓDULO 2.2.2)")
    print("    Expresión fuente C/Java: x = (a + b) * (c - d)")
    print("=================================================================")

    # Inicializar la Máquina Virtual
    vm = StackVirtualMachine()

    # Cargar valores iniciales de la memoria de variables (Entorno)
    vm.memory["a"] = 5
    vm.memory["b"] = 3
    vm.memory["c"] = 10
    vm.memory["d"] = 4

    print("\n1. ESTADO INICIAL DE LA MEMORIA DE VARIABLES:")
    for var, val in vm.memory.items():
        print(f"    Variable '{var}' = {val}")

    # Programa en Bytecode equivalente a: x = (a + b) * (c - d)
    # En RPN: a b + c d - * x =
    bytecode_program = [
        Instruction(OpCode.PUSH_VAR, "a"),  # PUSH a (5)
        Instruction(OpCode.PUSH_VAR, "b"),  # PUSH b (3)
        Instruction(OpCode.ADD),            # ADD (5 + 3 = 8)
        Instruction(OpCode.PUSH_VAR, "c"),  # PUSH c (10)
        Instruction(OpCode.PUSH_VAR, "d"),  # PUSH d (4)
        Instruction(OpCode.SUB),            # SUB (10 - 4 = 6)
        Instruction(OpCode.MULT),           # MULT (8 * 6 = 48)
        Instruction(OpCode.POP_VAR, "x"),   # POP_VAR x (Guarda 48 en 'x')
        Instruction(OpCode.PUSH_VAR, "x"),  # PUSH x para verificación de salida
        Instruction(OpCode.PRINT),          # PRINT muestra 48
        Instruction(OpCode.HALT)            # HALT
    ]

    # Cargar y ejecutar programa en la VM
    vm.load_code(bytecode_program)
    vm.run_with_trace()

    print("2. ESTADO FINAL DE LA MEMORIA TRAS LA EJECUCIÓN:")
    for var, val in vm.memory.items():
        print(f"    Variable '{var}' = {val}")
    print("=================================================================")

# Ejecutar el laboratorio
if __name__ == "__main__":
    run_bytecode_lab_demo()