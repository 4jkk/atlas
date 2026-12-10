import ast
import math
import operator
from datetime import datetime
from zoneinfo import ZoneInfo

OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
}


def current_time(timezone="Asia/Kolkata"):
    return datetime.now(ZoneInfo(timezone)).isoformat()


def calculate(expression):
    if len(expression) > 256:
        raise ValueError("Expression is too long.")
    tree = ast.parse(expression.strip(), mode="eval")

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
            value = evaluate(node.operand)
            if isinstance(node.op, ast.USub):
                value = -value
        elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            value = OPERATORS[type(node.op)](evaluate(node.left), evaluate(node.right))
        else:
            raise ValueError("Only arithmetic is supported.")
        if not math.isfinite(value) or abs(value) > 1e100:
            raise ValueError("Number exceeds the supported range.")
        return value

    return evaluate(tree.body)
