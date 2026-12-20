"""Small arithmetic expression interpreter. No eval, attribute or object access."""
import ast
import math
import operator

DEFAULT_FORMULA = 'max(0, sollbestand - vorhanden)'
VARIABLES = frozenset(('vorhanden', 'geliefert', 'verkauft', 'anfang', 'sollbestand', 'korrektur', 'sonstige'))
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
FUNCTIONS = {'min': min, 'max': max, 'abs': abs}


def _tree(expression):
    if not expression or len(expression) > 400:
        raise ValueError('Formel fehlt oder ist zu lang (max. 400 Zeichen).')
    try:
        tree = ast.parse(expression.strip(), mode='eval').body
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise ValueError('Ungültige Formelsyntax.') from exc
    if sum(1 for _ in ast.walk(tree)) > 100:
        raise ValueError('Formel ist zu komplex.')
    return tree


def _walk(node, values, validate=False):
    if isinstance(node, ast.Constant) and type(node.value) in (float, int):
        result = node.value
    elif isinstance(node, ast.Name) and node.id in VARIABLES:
        result = values.get(node.id, 0)
    elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = (_walk(n, values, validate) for n in (node.left, node.right))
        result = 1 if validate else OPS[type(node.op)](a, b)
    elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
        a = _walk(node.operand, values, validate)
        result = 1 if validate else UNARY[type(node.op)](a)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
        name = node.func.id
        args = [_walk(n, values, validate) for n in node.args]
        if (name == 'abs' and len(args) != 1) or (name != 'abs' and not 2 <= len(args) <= 10):
            raise ValueError('Falsche Anzahl an Funktionsargumenten.')
        result = 1 if validate else FUNCTIONS[name](*args)
    else:
        raise ValueError('Nur definierte Variablen, Zahlen, + - * /, min(), max(), abs() sind erlaubt.')
    if not math.isfinite(result) or abs(result) > 1e15:
        raise ValueError('Zahlenwert außerhalb des zulässigen Bereichs.')
    return result


def validate_formula(expression):
    _walk(_tree(expression), {}, True)


def calculate(expression, values):
    return float(_walk(_tree(expression), values))
