from dataclasses import dataclass
from typing import TYPE_CHECKING

from error import token_error
from expressions import (
    Assignment,
    Binary,
    Call,
    Expr,
    Grouping,
    Literal,
    Logical,
    Unary,
    Variable,
)
from statement import Block, Expression, If, Print, Var, While
from tokens import Token, TokenType

if TYPE_CHECKING:
    from expressions import Stmt


class ParseError(Exception):
    pass


@dataclass
class Parser:
    tokens: list[Token]
    current: int = 0

    def _advance(self) -> Token:
        if not self._is_at_end:
            self.current += 1
        return self._previous()

    def _check(self, token_type: TokenType) -> bool:
        if self._is_at_end:
            return False
        return self._peek().type == token_type

    def _consume(self, token_type: TokenType, error_msg: str) -> Token:
        if self._check(token_type):
            return self._advance()
        raise self._error(self._peek(), error_msg)

    def _error(self, token: Token, error_msg: str) -> ParseError:
        token_error(token, error_msg)
        return ParseError()

    @property
    def _is_at_end(self) -> bool:
        return self._peek().type == TokenType.EOF

    def _match(self, token_types: list[TokenType]) -> bool:
        for token_type in token_types:
            if self._check(token_type):
                self._advance()
                return True
        return False

    def _peek(self) -> Token:
        return self.tokens[self.current]

    def _previous(self) -> Token:
        return self.tokens[self.current - 1]

    def _synchronize(self) -> None:
        """
        Synchronize the parser state after an error has been hit.

        Synchronizing simply means we walk through the stream of tokens
        until we match a token which denotes a statement boundary.
        """
        self._advance()
        while not self._is_at_end:
            if self._previous().type == TokenType.SEMICOLON:
                return
            match self._peek().type:
                case TokenType.CLASS:
                    return
                case TokenType.FOR:
                    return
                case TokenType.FUN:
                    return
                case TokenType.IF:
                    return
                case TokenType.PRINT:
                    return
                case TokenType.RETURN:
                    return
                case TokenType.VAR:
                    return
                case TokenType.WHILE:
                    return
            self._advance()

    def assignment(self) -> Expr:
        expr = self.logic_or()
        if self._match([TokenType.EQUAL]):
            equals = self._previous()
            value = self.assignment()

            if isinstance(expr, Variable):
                name = expr.name
                return Assignment(name, value)

            self._error(equals, "Invalid assignment target.")

        return expr

    def expression(self) -> Expr:
        return self.assignment()

    def logic_or(self) -> Expr:
        expr = self.logic_and()

        while self._match([TokenType.OR]):
            operator = self._previous()
            right = self.logic_and()
            expr = Logical(expr, operator, right)

        return expr

    def logic_and(self) -> Expr:
        expr = self.equality()

        while self._match([TokenType.AND]):
            operator = self._previous()
            right = self.equality()
            expr = Logical(expr, operator, right)

        return expr

    def equality(self) -> Expr:
        expr = self.comparison()
        while self._match([TokenType.BANG_EQUAL, TokenType.EQUAL_EQUAL]):
            # _match advances current, so we need to check the previous
            # token to extract the operator.
            operator = self._previous()
            right = self.comparison()
            expr = Binary(expr, operator, right)
        return expr

    def comparison(self) -> Expr:
        expr = self.term()
        while self._match(
            [
                TokenType.GREATER,
                TokenType.GREATER_EQUAL,
                TokenType.LESS,
                TokenType.LESS_EQUAL,
            ]
        ):
            operator = self._previous()
            right = self.term()
            expr = Binary(expr, operator, right)
        return expr

    def term(self) -> Expr:
        expr = self.factor()
        while self._match([TokenType.MINUS, TokenType.PLUS]):
            operator = self._previous()
            right = self.factor()
            expr = Binary(expr, operator, right)
        return expr

    def factor(self) -> Expr:
        expr = self.unary()
        while self._match([TokenType.SLASH, TokenType.STAR]):
            operator = self._previous()
            right = self.unary()
            expr = Binary(expr, operator, right)
        return expr

    def unary(self) -> Expr:
        if self._match([TokenType.BANG, TokenType.MINUS]):
            operator = self._previous()
            right = self.unary()
            return Unary(operator, right)
        return self.call()

    def _finish_call(self, callee: Expr) -> Expr:
        MAX_FUNC_ARGS = 255

        arguments = []

        if not self._check(TokenType.RIGHT_PAREN):
            arguments.append(self.expression())

            while self._match([TokenType.COMMA]):
                if len(arguments) >= MAX_FUNC_ARGS:
                    # Don't halt, just report: this isn't invalid
                    # syntax in this version of the parser, but might
                    # become so in later implementations.
                    token_error(
                        self._peek(), f"Can't have more than {MAX_FUNC_ARGS} arguments."
                    )

                arguments.append(self.expression())

        paren = self._consume(TokenType.RIGHT_PAREN, "Expect ')' after arguments.")

        return Call(callee, paren, arguments)

    def call(self) -> Expr:
        expr = self.primary()

        while True:
            if self._match([TokenType.LEFT_PAREN]):
                expr = self._finish_call(expr)
            else:
                break

        return expr

    def primary(self) -> Expr:
        if self._match([TokenType.FALSE]):
            return Literal(False)
        if self._match([TokenType.TRUE]):
            return Literal(True)
        if self._match([TokenType.NIL]):
            return Literal(None)

        if self._match([TokenType.STRING, TokenType.NUMBER]):
            return Literal(self._previous().literal)

        if self._match([TokenType.IDENTIFIER]):
            return Variable(self._previous())

        if self._match([TokenType.LEFT_PAREN]):
            expr = self.expression()
            self._consume(TokenType.RIGHT_PAREN, "Expect ')' after expression.")
            return Grouping(expr)

        # If none of the cases have matched so far, we are sitting on a
        # token which cannot start an expression.
        raise self._error(self._peek(), "Expect expression.")

    # Statements

    def expression_statement(self) -> Expression:
        value = self.expression()
        self._consume(TokenType.SEMICOLON, "Expect ';' after value.")
        return Expression(value)

    def _for_statement(self) -> "Stmt":
        self._consume(TokenType.LEFT_PAREN, "Expect '(' after 'for'.")

        # Desugar a FOR statement so it can be represented to the
        # interpreter as a WHILE statement.
        # 1. Find the initializer.
        initializer = None
        if self._match([TokenType.SEMICOLON]):
            # Initializer has been skipped e.g. "for (;;) { ... }"
            initializer = None
        elif self._match([TokenType.VAR]):
            initializer = self._var_declaration()
        else:
            initializer = self.expression_statement()

        # 2. Find the condition.
        condition = None
        if not self._check(TokenType.SEMICOLON):
            condition = self.expression()
        self._consume(TokenType.SEMICOLON, "Expect ';' after loop condition.")

        # 3. Find the increment.
        increment = None
        if not self._check(TokenType.RIGHT_PAREN):
            increment = self.expression()
        self._consume(TokenType.RIGHT_PAREN, "Expect ')' after for clauses.")

        body = self.statement()

        # Desugar, building up the body part-by-part as it appears in
        # the user-entered FOR loop.
        if increment is not None:
            body = Block([body, Expression(increment)])

        if condition is None:
            condition = Literal(True)
        body = While(condition, body)

        if initializer is not None:
            body = Block([initializer, body])

        return body

    def if_statement(self) -> If:
        self._consume(TokenType.LEFT_PAREN, "Expect '(' after 'if'.")
        condition = self.expression()
        self._consume(TokenType.RIGHT_PAREN, "Expect ')' after if condition.")

        then_branch = self.statement()
        else_branch = None

        if self._match([TokenType.ELSE]):
            else_branch = self.statement()

        return If(condition, then_branch, else_branch)

    def print_statement(self) -> Print:
        value = self.expression()
        self._consume(TokenType.SEMICOLON, "Expect ';' after value.")
        return Print(value)

    def _block(self) -> list["Stmt"]:
        statements = []

        while not self._check(TokenType.RIGHT_BRACE) and not self._is_at_end:
            statements.append(self.declaration())

        self._consume(TokenType.RIGHT_BRACE, "Expect '}' after block.")
        return statements

    def statement(self) -> "Stmt":
        if self._match([TokenType.FOR]):
            return self._for_statement()

        if self._match([TokenType.IF]):
            return self.if_statement()

        if self._match([TokenType.PRINT]):
            return self.print_statement()

        if self._match([TokenType.WHILE]):
            return self._while_statement()

        if self._match([TokenType.LEFT_BRACE]):
            return Block(self._block())

        return self.expression_statement()

    def _var_declaration(self) -> Var:
        name = self._consume(TokenType.IDENTIFIER, "Expect variable name.")

        initializer = None
        if self._match([TokenType.EQUAL]):
            initializer = self.expression()

        self._consume(TokenType.SEMICOLON, "Expect ';' after variable declaration.")
        return Var(name=name, initializer=initializer)

    def _while_statement(self) -> "Stmt":
        self._consume(TokenType.LEFT_PAREN, "Expect '(' after 'while'.")
        condition = self.expression()
        self._consume(TokenType.RIGHT_PAREN, "Expect ')' after while condition.")

        body = self.statement()
        return While(condition, body)

    def declaration(self) -> "Stmt | None":
        try:
            if self._match([TokenType.VAR]):
                return self._var_declaration()
            return self.statement()
        except ParseError:
            self._synchronize()

    def parse(self) -> list["Stmt"]:
        """
        Main entrypoint for the parser.
        """
        statements = []

        while not self._is_at_end:
            statements.append(self.declaration())

        return statements
