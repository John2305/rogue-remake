"""Static check: every key-reading generator function in core must be called with `yield from`.

core uses generators to model the original's readchar(); a call missing `yield from` silently does nothing, so this
finds such mistakes on the syntax tree.
"""

import ast
import os
import unittest

CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core")


def _gen_functions(trees):
    names = set()
    for tree in trees.values():
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for sub in ast.walk(node):
                    if isinstance(sub, (ast.Yield, ast.YieldFrom)):
                        # only yields in this function's own body (not in nested functions)
                        names.add(node.name)
                        break
    return names


class TestGeneratorCalls(unittest.TestCase):
    def test_yield_from_everywhere(self):
        trees = {}
        for fn in sorted(os.listdir(CORE)):
            if fn.endswith(".py"):
                with open(os.path.join(CORE, fn), encoding="utf-8") as f:
                    trees[fn] = ast.parse(f.read(), fn)
        gens = _gen_functions(trees)
        gens.discard("_main_loop")
        bad = []
        for fn, tree in trees.items():
            parents = {}
            for node in ast.walk(tree):
                for ch in ast.iter_child_nodes(node):
                    parents[ch] = node
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
                if name not in gens:
                    continue
                par = parents.get(node)
                if isinstance(par, ast.YieldFrom):
                    continue
                # except the main loop the Game driver starts with next()/gen.send()
                if name in ("command",) and fn == "game.py":
                    continue
                bad.append(f"{fn}:{node.lineno} {name}()")
        self.assertEqual(bad, [], "generator called without 'yield from'")


if __name__ == "__main__":
    unittest.main()
