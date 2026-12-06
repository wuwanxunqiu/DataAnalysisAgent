"""Validate PostgreSQL statements before sending them over MCP."""
from pglast import ast, parse_sql
from pglast.parser import ParseError
from pglast.visitors import Visitor


class MCPError(RuntimeError):
    pass


class ReadOnlyViolation(MCPError):
    pass


class _ReadOnlySelect(Visitor):
    def visit_SelectStmt(self, ancestors, node):
        if node.intoClause or node.lockingClause:
            raise ReadOnlyViolation("查询不能写入新表或锁定数据。")

    def visit_CommonTableExpr(self, ancestors, node):
        if not isinstance(node.ctequery, ast.SelectStmt):
            raise ReadOnlyViolation("公用表表达式必须为只读 SELECT。")


def validate_read_only(sql: str):
    try:
        statements = parse_sql(sql)
    except ParseError as error:
        raise MCPError(f"PostgreSQL 语法错误：{error}") from None
    if len(statements) != 1 or not isinstance(statements[0].stmt, ast.SelectStmt):
        raise ReadOnlyViolation("每次只允许执行一条只读 SELECT。")
    _ReadOnlySelect()(statements[0].stmt)
