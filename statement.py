from abc import ABC, abstractmethod
from dataclasses import dataclass

from expressions import Expr, Visitor
from tokens import Token


class Stmt(ABC):
    """
    Base class of all statements.
    """

    @abstractmethod
    def accept[R](self, visitor: Visitor[R]) -> R: ...


# Concrete statements


@dataclass
class Expression(Stmt):
    expr: Expr

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_expression_stmt(self)


@dataclass
class If(Stmt):
    condition: Expr
    then_branch: Stmt
    else_branch: Stmt | None = None

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_if_stmt(self)


@dataclass
class Print(Stmt):
    expr: Expr

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_print_stmt(self)


@dataclass
class While(Stmt):
    condition: Expr
    body: Stmt

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_while_stmt(self)


@dataclass
class Var(Stmt):
    # A variable declaration doesn't have to be initialized in Lox.
    initializer: Expr | None
    name: Token

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_var_stmt(self)


@dataclass
class Block(Stmt):
    # A Block contains a list of 0 or more statements.
    statements: list[Stmt]

    def accept[R](self, visitor: Visitor[R]) -> R:
        return visitor.visit_block_stmt(self)
