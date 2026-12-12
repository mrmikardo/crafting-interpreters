import time
from typing import TYPE_CHECKING, cast

from error import error
from expressions import Logical, Visitor
from statement import Expression, Print
from tokens import Token, TokenType

if TYPE_CHECKING:
    from expressions import (
        Assignment,
        Binary,
        Call,
        Expr,
        Grouping,
        Literal,
        Unary,
        Variable,
    )
    from statement import Block, If, Stmt, Var, While


class RuntimeError(Exception):
    token: Token

    def __init__(self, token: Token, message: str) -> None:
        super().__init__(message)
        self.token = token


class LoxCallable:
    # TODO: this currently lets us call anything e.g. strings
    # without any error handling. Fix this.

    callee: object | None
    arguments: list[object]

    def __init__(
        self, callee: object | None = None, arguments: list[object] | None = None
    ) -> None:
        self.callee = callee
        self.arguments = arguments or []

    @property
    def arity(self) -> int:
        return len(self.arguments)

    def call(self, interpreter: "Interpreter") -> object:
        pass


class Environment:
    parent: "Environment | None"
    values: dict

    def __init__(self, parent: "Environment | None" = None) -> None:
        self.parent = parent
        self.values = {}

    def assign(self, name: Token, value: object) -> None:
        if name.lexeme in self.values:
            self.values[name.lexeme] = value
            return

        # If name isn't in this environment, it might be in one of the
        # parent environments.
        if self.parent is not None:
            return self.parent.assign(name, value)

        raise RuntimeError(name, f"{name} is undefined.")

    def define(self, name: str, value: object) -> None:
        self.values[name] = value

    def get(self, name: Token) -> object:
        if name.lexeme in self.values:
            return self.values[name.lexeme]

        # If name isn't in this environment, it might be in one of the
        # parent environments.
        if self.parent is not None:
            return self.parent.get(name)

        raise RuntimeError(name, f"Undefined variable '{name.lexeme}'.")


class Interpreter(Visitor[object]):
    _environment: Environment
    globals: Environment

    def __init__(self) -> None:
        self.globals = Environment()
        self._environment = self.globals

        clock = LoxCallable()
        clock.call = lambda interpreter: time.time.monotonic()

        self.globals.define("clock", clock)

    def _assert_number_operand(self, operator: Token, operand: object) -> None:
        if isinstance(operand, int):
            return
        raise RuntimeError(operator, "Operand must be a number.")

    def _assert_number_operands(
        self, operator: Token, left: object, right: object
    ) -> None:
        if isinstance(left, float) and isinstance(right, float):
            return
        raise RuntimeError(operator, "Operands must be a number.")

    def _evaluate(self, expr: "Expr") -> object:
        return expr.accept(self)

    def _is_equal(self, a: object, b: object) -> bool:
        if a is None and b is None:
            return True
        if a is None:
            # b is not None
            return False
        return a.__eq__(b)

    def _stringify(self, obj: object) -> str:
        if obj is None:
            return "nil"

        if isinstance(obj, int):
            text = str(obj)
            if text.endswith(".0"):
                text = text[0 : len(text) - 2]
            return text

        return str(obj)

    def _truthy(self, obj: object) -> bool:
        """
        False and nil are falsey; everything else is truthy.
        """
        if obj is None:
            return False
        if isinstance(obj, bool):
            return bool(obj)
        return True

    def _execute(self, statement: "Stmt") -> object:
        return statement.accept(self)

    def interpret(self, statements: list["Stmt"]) -> object:
        """
        Entrypoint for the Interpreter class.
        """
        res = None

        try:
            for statement in statements:
                res = self._execute(statement)
        except RuntimeError as e:
            error(0, str(e))

        return res

    # Visitor methods

    def visit_logical_expr(self, expr: "Logical") -> object:
        left = self._evaluate(expr.left)

        # If it's a logical OR, then it's sufficient to evaluate the
        # left hand side and return it if it's truthy. If it's a logical
        # AND and left is False, then we don't need to do any further
        # evaluation - the expression is categorically false.
        if expr.operator.type == TokenType.OR:
            if bool(left):
                return left
        elif not bool(left):
            return left

        # A logical AND whose left hand side is truthy: evaluate the
        # right hand side.
        return self._evaluate(expr.right)

    def visit_literal_expr(self, expr: "Literal") -> object:
        return expr.value

    def visit_grouping_expr(self, expr: "Grouping") -> object:
        return self._evaluate(expr)

    def visit_unary_expr(self, expr: "Unary") -> object:
        right = self._evaluate(expr)

        match expr.operator.type:
            case TokenType.MINUS:
                self._assert_number_operand(expr.operator, right)
                return -cast(int, right)
            case TokenType.BANG:
                return not self._truthy(right)

        # Unreachable
        return None

    def visit_binary_expr(self, expr: "Binary") -> object:
        left = self._evaluate(expr.left)
        right = self._evaluate(expr.right)

        match expr.operator.type:
            case TokenType.MINUS:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) - int(right)
            case TokenType.PLUS:
                if isinstance(left, float) and isinstance(right, float):
                    return float(left) + float(right)
                elif isinstance(left, str) and isinstance(right, str):
                    return str(left) + str(right)
                else:
                    raise RuntimeError(
                        expr.operator, "Operands must be two numbers or two strings."
                    )
            case TokenType.SLASH:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) / int(right)
            case TokenType.STAR:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) * int(right)
            case TokenType.GREATER:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) > int(right)
            case TokenType.GREATER_EQUAL:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) >= int(right)
            case TokenType.LESS:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) < int(right)
            case TokenType.LESS_EQUAL:
                self._assert_number_operands(expr.operator, left, right)
                return int(left) <= int(right)
            case TokenType.BANG_EQUAL:
                return not self._is_equal(left, right)
            case TokenType.EQUAL_EQUAL:
                return self._is_equal(left, right)

        # Unreachable
        return None

    def visit_call_expr(self, expr: "Call") -> object:
        callee = self._evaluate(expr.callee)

        arguments = []
        for arg in expr.arguments:
            arguments.append(self._evaluate(arg))

        func = LoxCallable(callee, arguments)

        # Check arity is correct.
        if len(arguments) != func.arity:
            raise RuntimeError(
                expr.paren, f"Expected {func.arity} but got {len(arguments)}."
            )

        return func.call(self)

    def visit_var_expr(self, expr: "Variable") -> object:
        return self._environment.get(expr.name)

    # Statements

    def visit_expression_stmt(self, stmt: Expression) -> object:
        return self._evaluate(stmt.expr)

    def visit_if_stmt(self, stmt: "If") -> None:
        if bool(self._evaluate(stmt.condition)):
            self._execute(stmt.then_branch)
        elif stmt.else_branch is not None:
            self._execute(stmt.else_branch)

    def visit_print_stmt(self, stmt: Print) -> None:
        value = self._evaluate(stmt.expr)
        print(str(value))

    def visit_var_stmt(self, stmt: "Var") -> None:
        value = None

        if stmt.initializer is not None:
            value = self._evaluate(stmt.initializer)

        self._environment.define(stmt.name.lexeme, value)

    def visit_while_stmt(self, stmt: "While") -> None:
        while bool(self._evaluate(stmt.condition)):
            self._execute(stmt.body)

    def visit_assignment_expr(self, expr: "Assignment") -> object:
        value = self._evaluate(expr.value)
        self._environment.assign(expr.name, value)
        return value

    def _execute_block(
        self, statements: list["Stmt"], environment: Environment
    ) -> None:
        prev = self._environment

        try:
            self._environment = environment
            for statement in statements:
                self._execute(statement)
        finally:
            self._environment = prev

    def visit_block_stmt(self, stmt: "Block") -> None:
        return self._execute_block(stmt.statements, Environment(self._environment))
