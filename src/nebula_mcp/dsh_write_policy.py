"""Positive, offline allowlist for a single YueShu 5.3 graph write.

This is a subset of scanner.lex, Keywords.h and parser.yy, not a general GQL
parser or a substitute for server validation or authorization. Keep every
allowlisted production explicit; in particular, never skip a balanced body.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Literal


class _Rejected(Exception):
    pass


_MAX_CHARS = 65_536
_MAX_TOKENS = 8_192
_MAX_DEPTH = 32
_SPACE = " \t\n\v\f\r"
_WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9$]*")
_PARAMETER = re.compile(r"\$[A-Za-z_0-9$]*")
_NUMBER = re.compile(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
_LINE_COMMENT = re.compile(r"(?:--|//)[^\r\n]*")
_HEX = frozenset("0123456789abcdefABCDEF")
_UNENCODABLE = re.compile(r"[\x00\ud800-\udfff]")
# Preserve longest-match scanner tokens even when the grammar will reject them.
_PUNCT = re.compile(
    r"\]~>|\]->|<=>|<\*>|<#>|<-\[|<~\[|<->|<-/|<~/|/->|/~>|\.\.\.|\|\+\||"
    r"\]-|\]~|\|\||::|\.\.|>=|<=|<>|<-|<~|-\[|-/|\+=|-=|&=|\|=|->|/~|~\[|~>|~/|\.@|"
    r"[&*^:,=!?<>\[\]{}().+%/;@~|-]"
)

# Scanner words that the grammar does not accept as regular identifiers
# (including scanner keywords absent from parser.yy's non_reserved_keyword).
# Also reserve procedural/admin heads that we don't need in identifier slots.
_NON_IDENTIFIER_WORDS = """
GRAPH TABLE ABSTRACT AGGREGATE AGGREGATES ALTER CATALOG CLEAR CLONE CONSTRAINT
CURRENT_ROLE CURRENT_USER DATA DIRECTORY DRYRUN EXACT EXISTING FUNCTION GQLSTATUS GRANT
INSTANT INFINITY NAN NUMBER NUMERIC ON OPEN PARTITION PROCEDURE PRODUCT PROJECT QUERY
RECORDS REFERENCE RENAME REVOKE SYSTEM_USER TEMPORAL UNIQUE UNIT VALUES WHITESPACE ALL AND
ANY ARRAY AS ASC ASCENDING AT BIG BIGINT BINARY BOOL BOOLEAN BOTH BY BYTES CALL CASE CAST
CHAR CHARACTERISTICS CLOSE COALESCE COMMIT COPY CREATE CURRENT_DATE CURRENT_GRAPH
CURRENT_PROPERTY_GRAPH CURRENT_SCHEMA CURRENT_TIME CURRENT_TIMESTAMP DATETIME DEC DECIMAL
DELETE DESC DESCENDING DETACH DISTINCT DOUBLE DROP DURATION DURATION_BETWEEN ELSE END
EXCEPT EXISTS EXTERNAL FALSE FILTER FINISH FLOAT FLOAT16 FLOAT32 FLOAT64 FLOAT128 FLOAT256
FOR FROM FULLTEXT GROUP HAVING HOME_GRAPH HOME_PROPERTY_GRAPH HOME_SCHEMA IF IMPLIES IN
INSERT INT INTEGER INT8 INTEGER8 INT16 INTEGER16 INT32 INTEGER32 INT64 INTEGER64 INT128
INTEGER128 INT256 INTEGER256 INTERSECT INTERVAL IS LEADING LET LIKE LIMIT LIST LOCAL
LOCAL_DATETIME LOCAL_TIME LOCAL_TIMESTAMP MAP MATCH NEXT NODETACH NORMALIZE NOT NOTHING
NULL NULLS NULLIF OF OFFSET OPTIONAL OR ORDER OTHERWISE PRECISION PROPERTY_EXISTS REAL
RECORD REMOVE REPLACE RESET RETURN ROLLBACK SCHEMA SELECT SESSION SESSION_USER SET SIGNED
SKIP SMALL SMALLINT START STRING THEN TIME TIMESTAMP TRAILING TRIM TRUE TYPED UBIGINT UINT
UINT8 UINT16 UINT32 UINT64 UINT128 UINT256 UNION UNKNOWN UNSIGNED USE USMALLINT VALUE
VARBINARY VARCHAR VARIABLE VECTOR WHEN WHERE WITH XOR YIELD ZONED ZONED_TIME
ZONED_DATETIME BALANCE BREAK CONTINUE DESCRIBE ELSEIF FINALLY GLOBAL INVITE IMPORT KILL
PER ROLE SHOW SUBMIT STOP WHILE SAMPLE MAPAGG APPEND COSINE DOT EUCLIDEAN TYPE TUPLE AGG
ANDAGG CANCEL CBO CONSTRUCT_NODE DECORRELATED DISTRIBUTED EXPORT FIRST_FETCH INTO LEFT
MODIFY ORAGG PEERS RANDOM RETURNS RIGHT SERVICE TOPKAGG UNQ_NBR UNIQUE_NEIGHBOR UPDATE
VECTOR_DISTANCE APPROX APPROXIMATE LOG_DEBUG LOG_INFO LOG_WARN LOG_ERROR LOG_FATAL POINT
POINTZ POINTM POINTZM LINESTRING POLYGON GEOGRAPHY GEOMETRY SRID SPATIAL
ADD ADMIN ALTER COMPACT CONFIG DO EXPLAIN LOGOUT PROFILE REBUILD RESTART TRUNCATE UNSET
ELEMENTBINDINGS EDGEBINDINGS RELATIONSHIPBINDINGS
"""
_NOT_NAMES = frozenset(_NON_IDENTIFIER_WORDS.split())

# These Flex rules consume separators (including ordinary comments) between
# words, and can match a prefix of the last word. Reject partial matches instead
# of incorrectly handing the whole last word to the parser as an identifier.
_COMPOUNDS: dict[str, list[tuple[str, ...]]] = {}
for _phrase in (
    "IS SOURCE",
    "IS NOT SOURCE",
    "IS DESTINATION",
    "IS NOT DESTINATION",
    "IS NULL",
    "IS NOT NULL",
    "NOT NULL",
    "IS NOT",
    "IS DIRECTED",
    "IS NOT DIRECTED",
    "IS LABELED",
    "IS NOT LABELED",
    "IS TYPED",
    "IS NOT TYPED",
    "IS ELEMENT TYPED",
    "IS NOT ELEMENT TYPED",
    "IF NOT EXISTS",
    "GROUP BY",
    "PER PATH",
    "PER NODE",
    "PER VERTEX",
    "PER PARTITION",
    "GRAPH TYPE",
    "GRAPH TYPES",
    "PROPERTY GRAPH",
    "PROPERTY GRAPH TYPE",
    "PROPERTY GRAPH TYPES",
    "TEMP GRAPH",
    "TEMPORARY GRAPH",
    "PROPERTY TEMP GRAPH",
    "PROPERTY TEMPORARY GRAPH",
    "BINDING TABLE",
    "ELEMENT BINDINGS",
    "EDGE BINDINGS",
    "RELATIONSHIP BINDINGS",
    "WITHOUT PROPERTIES",
    "LANGUAGE CPP",
    "LANGUAGE GQL",
    "RETURNS NULL ON NULL INPUT",
    "CALLED ON NULL INPUT",
    "RENAME TO",
):
    _words = tuple(_phrase.split())
    _COMPOUNDS.setdefault(_words[0], []).append(_words)
_COMPOUND_CONTINUES = frozenset(
    word for phrases in _COMPOUNDS.values() for phrase in phrases for word in phrase[:-1]
)


_SQ = "<single string>"
_DQ = "<double quoted>"
_EMPTY_DQ = "<empty double quoted>"
_BQ = "<backtick>"
_INT = "<integer>"
_NUM = "<number>"
_PARAM = "<parameter>"
_EOF = "<end>"
_STRINGS = (_SQ, _DQ, _EMPTY_DQ)


def _quoted_end(source: str, start: int) -> int:
    quote = source[start]
    i = start + 1
    while i < len(source):
        char = source[i]
        i += 1
        if char == quote:
            return i
        if char != "\\":
            continue
        if i == len(source):
            break
        escape = source[i]
        i += 1
        if escape in "'\"\\tbnrf":
            continue
        width = {"u": 4, "U": 6}.get(escape)
        if width is None:
            raise _Rejected
        digits = source[i : i + width]
        if len(digits) != width or any(d not in _HEX for d in digits):
            raise _Rejected
        codepoint = int(digits, 16)
        if codepoint == 0 or 0xD800 <= codepoint <= 0xDFFF or codepoint > 0x10FFFF:
            raise _Rejected
        i += width
    raise _Rejected


def _raw_tokens(source: str) -> Iterator[str]:
    i = 0
    can_start_line_comment = True
    while i < len(source):
        char = source[i]
        if char in _SPACE:
            i += 1
            continue
        if comment := _LINE_COMMENT.match(source, i):
            # Flex can end a compound token *inside* a line comment: its
            # separator regexp can consume less than the complete comment
            # before matching the next keyword. Do not guess where it ends.
            if not can_start_line_comment:
                raise _Rejected
            # These are comments in YueShu, but look like path operators in
            # other dialects. Don't silently remove an apparent MATCH edge.
            if source.startswith(("-->", "--(", "--["), i):
                raise _Rejected
            i = comment.end()
        elif source.startswith("/*", i):
            # /*+ is a backend hints token, not ignorable trivia.
            end = source.find("*/", i + 2)
            if end == -1 or source.startswith("/*+", i):
                raise _Rejected
            i = end + 2
        elif char in "'\"`":
            can_start_line_comment = True
            end = _quoted_end(source, i)
            if char == "'":
                yield _SQ
            elif char == '"':
                yield _EMPTY_DQ if end == i + 2 else _DQ
            elif end != i + 2:
                yield _BQ
            else:
                raise _Rejected
            i = end
        elif word := _WORD.match(source, i):
            token = word[0].upper()
            i = word.end()
            if "$" in token or (token == "X" and source.startswith("'", i)):
                raise _Rejected
            if token in ("ARRAY", "LIST") and source.startswith("<", i):
                token = "LIST<"
                i += 1
            can_start_line_comment = token not in _COMPOUND_CONTINUES
            yield token
        elif parameter := _PARAMETER.match(source, i):
            if len(parameter[0]) == 1 or "$" in parameter[0][1:]:
                raise _Rejected
            i = parameter.end()
            can_start_line_comment = True
            yield _PARAM
        elif number := _NUMBER.match(source, i):
            i = number.end()
            can_start_line_comment = True
            # Unsupported base prefixes, suffixes, and digit separators must
            # not silently split the scanner's numeric token.
            if _WORD.match(source, i) or source.startswith("$", i):
                raise _Rejected
            yield _INT if number[0].isdigit() else _NUM
        elif punct := _PUNCT.match(source, i):
            i = punct.end()
            can_start_line_comment = True
            yield punct[0]
        else:
            raise _Rejected


def _lex(source: str) -> list[str]:
    if len(source) > _MAX_CHARS or _UNENCODABLE.search(source):
        raise _Rejected
    raw = []
    for token in _raw_tokens(source):
        raw.append(token)
        if len(raw) > _MAX_TOKENS:
            raise _Rejected

    tokens = []
    i = 0
    while i < len(raw):
        best: tuple[str, ...] = ()
        for words in _COMPOUNDS.get(raw[i], ()):
            end = i + len(words)
            if end > len(raw) or not _WORD.fullmatch(raw[end - 1]):
                continue
            if (
                tuple(raw[i : end - 1]) == words[:-1]
                and raw[end - 1].startswith(words[-1])
                and (len(words), len(words[-1])) > (len(best), len(best[-1]) if best else 0)
            ):
                best = words
        if best:
            i += len(best)
            if raw[i - 1] != best[-1]:
                raise _Rejected
            tokens.append(" ".join(best).removeprefix("PROPERTY "))
        else:
            tokens.append(raw[i])
            i += 1
    return tokens + [_EOF]


_INSERT_EDGES = {"-[": ("]->",), "<-[": ("]-",), "~[": ("]~",)}
_MATCH_EDGES = {
    "-[": ("]->", "]-"),
    "<-[": ("]-", "]->"),
    "~[": ("]~", "]~>"),
    "<~[": ("]~",),
}
_ELEMENT_KINDS = ("NODE", "VERTEX", "EDGE", "RELATIONSHIP")
_TYPED = ("TYPED", "::")
_TEMPORALS = ("DATE", "TIME", "DATETIME", "TIMESTAMP", "DURATION")
_SCALAR_TYPES = (
    "BOOL",
    "BOOLEAN",
    "STRING",
    "VARCHAR",
    "INT",
    "INT8",
    "INT16",
    "INT32",
    "INT64",
    "UINT",
    "UINT8",
    "UINT16",
    "UINT32",
    "UINT64",
    "FLOAT",
    "FLOAT32",
    "FLOAT64",
    "DOUBLE",
    "DATE",
)


class _Parser:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _peek(self, ahead: int = 0) -> str:
        i = self.pos + ahead
        return self.tokens[i] if i < len(self.tokens) else _EOF

    def _take(self, *choices: str) -> str | None:
        token = self._peek()
        if token in choices:
            self.pos += 1
            return token
        return None

    def _need(self, *choices: str) -> str:
        token = self._take(*choices)
        if token is None:
            raise _Rejected
        return token

    def _is_name(self, *, variable: bool = False) -> bool:
        token = self._peek()
        return (
            token == _BQ
            or (not variable and token == _DQ)
            or (token not in _NOT_NAMES and _WORD.fullmatch(token) is not None)
        )

    def _name(self, *, variable: bool = False) -> None:
        if not self._is_name(variable=variable):
            raise _Rejected
        self.pos += 1

    def _comma_list(self, item: Callable[[], None]) -> None:
        item()
        while self._take(","):
            item()

    def _enclosed(
        self, left: str, right: str, item: Callable[[], None], *, empty: bool = False
    ) -> None:
        self._need(left)
        if not (empty and self._take(right)):
            self._comma_list(item)
            self._need(right)

    def _catalog_name(self) -> None:
        if self._take("HOME_SCHEMA", "CURRENT_SCHEMA", "."):
            self._need("/")
            self._name()
        else:
            absolute = self._take("/")
            self._name()
            if absolute:
                while self._take("/"):
                    self._name()
        while self._take("."):
            self._name()

    def _schema_path(self) -> None:
        absolute = self._take("/")
        self._name()
        if absolute:
            while self._take("/"):
                self._name()

    def _if_exists(self, *, creating: bool) -> None:
        if creating:
            self._take("IF NOT EXISTS")
        elif self._take("IF"):
            self._need("EXISTS")

    # The expression subset contains no provision for function or member calls,
    # graph expressions, lambdas, subqueries, or general expression bodies.
    def _expr(self, depth: int = 0) -> None:
        if depth > _MAX_DEPTH:
            raise _Rejected
        self._predicate(depth)
        while self._take("OR", "XOR", "AND"):
            self._predicate(depth)

    def _predicate(self, depth: int) -> None:
        while self._take("NOT"):
            pass
        self._arithmetic(depth)
        if self._take("=", "<>", "<", ">", "<=", ">=", "IN", "LIKE"):
            self._arithmetic(depth)
        elif self._peek() == "NOT" and self._peek(1) == "IN":
            self.pos += 2
            self._arithmetic(depth)
        elif not self._take("IS NULL", "IS NOT NULL") and self._take("IS", "IS NOT"):
            self._need("TRUE", "FALSE", "UNKNOWN")

    def _arithmetic(self, depth: int) -> None:
        self._atom(depth)
        while self._take("+", "-", "*", "/", "%", "||"):
            self._atom(depth)

    def _atom(self, depth: int) -> None:
        if self._take("+", "-"):
            self._need(_INT, _NUM)
        elif self._take("("):
            self._expr(depth + 1)
            self._need(")")
        elif self._peek() == "[":
            self._enclosed("[", "]", lambda: self._expr(depth + 1), empty=True)
        elif self._peek() in ("{", "RECORD"):
            self._take("RECORD")
            self._enclosed("{", "}", lambda: self._property_value(depth + 1), empty=True)
        elif self._peek() in _TEMPORALS and self._peek(1) in _STRINGS:
            self.pos += 2
        elif not self._take(_INT, _NUM, _PARAM, "TRUE", "FALSE", "UNKNOWN", "NULL", *_STRINGS):
            self._name(variable=True)
        while self._take("."):
            self._name()

    def _property_value(self, depth: int = 0) -> None:
        self._name()
        self._need(":")
        self._expr(depth)

    def _labels(self) -> None:
        self._name()
        while self._take("&"):
            self._name()

    def _pattern_filler(self, *, insert: bool) -> None:
        has_filler = self._is_name(variable=True)
        if has_filler:
            self._name(variable=True)
        has_labels = bool(self._take(":", "IS"))
        if has_labels:
            has_filler = True
            self._labels()
            if not insert:
                while self._take("|"):
                    self._labels()
        type_markers = ("@", "TYPED") if insert else ("@",)
        if (not insert or not has_labels) and self._take(*type_markers):
            has_filler = True
            self._name()
        if self._peek() == "{":
            has_filler = True
            self._enclosed("{", "}", self._property_value, empty=True)
        elif not insert and self._take("WHERE"):
            self._expr()
        if insert and not has_filler:
            raise _Rejected

    def _node(self, *, insert: bool) -> None:
        self._need("(")
        self._pattern_filler(insert=insert)
        self._need(")")

    def _path(self, *, insert: bool) -> None:
        if not insert and self._is_name(variable=True) and self._peek(1) == "=":
            self.pos += 2
        self._node(insert=insert)
        edges = _INSERT_EDGES if insert else _MATCH_EDGES
        while True:
            if start := self._take(*edges):
                self._pattern_filler(insert=insert)
                self._need(*edges[start])
            elif insert or not self._take("<-", "-", "->", "~", "<~", "~>", "<->"):
                break
            self._node(insert=insert)

    def _set_item(self) -> None:
        self._name(variable=True)
        if self._take("."):
            self._name()
            self._need("=")
            self._expr()
        else:
            self._need(":", "IS")
            self._name()

    def _dml(self) -> None:
        if self._take("INSERT"):
            if self._take("OR"):
                self._need("REPLACE", "IGNORE", "UPDATE")
            self._comma_list(lambda: self._path(insert=True))
            return
        self._need("MATCH")
        self._comma_list(lambda: self._path(insert=False))
        if self._take("WHERE"):
            self._expr()
        if self._take("FILTER"):
            self._take("WHERE")
            self._expr()
        if self._take("SET"):
            self._comma_list(self._set_item)
        else:
            self._take("DETACH", "NODETACH")
            self._need("DELETE")
            self._comma_list(lambda: self._name(variable=True))

    def _value_type(self, depth: int = 0) -> None:
        if depth > _MAX_DEPTH:
            raise _Rejected
        if self._take("LIST<"):
            self._value_type(depth + 1)
            self._need(">")
        elif mark := self._take("SET", "MAP"):
            self._need("<")
            self._value_type(depth + 1)
            if mark == "MAP":
                self._need(",")
                self._value_type(depth + 1)
            self._need(">")
        elif self._take("VECTOR"):
            self._need("<")
            self._need(_INT)
            self._need(",")
            self._need("FLOAT", "FLOAT32")
            self._need(">")
        elif self._take("DECIMAL", "DEC"):
            if self._take("("):
                self._need(_INT)
                if self._take(","):
                    self._need(_INT)
                self._need(")")
        elif self._take("LOCAL", "ZONED"):
            self._need("TIME", "DATETIME")
        elif self._take("GEOGRAPHY"):
            if self._take("("):
                self._need("POINT", "LINESTRING", "POLYGON", "ANY")
                self._need(")")
        else:
            self._need(*_SCALAR_TYPES)
        while self._take("LIST", "ARRAY"):
            pass

    def _property_definition(self) -> None:
        self._name()
        self._take(*_TYPED)
        self._value_type()
        while self._peek() in ("DEFAULT", "NULL", "NOT NULL", "PRIMARY", "MULTIEDGE"):
            if self._take("DEFAULT"):
                self._expr()
            elif self._take("PRIMARY", "MULTIEDGE"):
                self._need("KEY")
            else:
                self._need("NULL", "NOT NULL")

    def _type_properties(self) -> None:
        self._need("{")
        if self._take("}"):
            return
        options_only = False
        while True:
            if option := self._take("PRIMARY", "MULTIEDGE"):
                options_only = True
                self._need("KEY")
                self._enclosed("(", ")", self._name, empty=option == "MULTIEDGE")
            elif options_only:
                raise _Rejected
            else:
                self._property_definition()
            if not self._take(","):
                break
        self._need("}")

    def _type_filler(self) -> None:
        has_labels = True
        if self._take("LABEL"):
            self._name()
        elif self._take("LABELS", ":", "IS"):
            self._labels()
        else:
            has_labels = False
        if not has_labels or self._peek() == "{":
            self._type_properties()

    def _node_type_ref(self) -> None:
        self._need("(")
        self._name()
        self._need(")")

    def _type_pattern(self, kind: str) -> None:
        self._need("(")
        if kind in ("NODE", "VERTEX"):
            self._type_filler()
            self._need(")")
        else:
            self._name()
            self._need(")")
            start = self._need(*_INSERT_EDGES)
            self._type_filler()
            self._need(*_INSERT_EDGES[start])
            self._node_type_ref()

    def _type_definition(self) -> None:
        kind = self._need(*_ELEMENT_KINDS)
        self._take("TYPE")
        self._name()
        self._type_pattern(kind)

    def _rename_property(self) -> None:
        self._name()
        self._need("TO")
        self._name()

    def _alter_type_op(self, action: str) -> None:
        if action in ("ADD", "DROP") and self._take("LABELS"):
            self._if_exists(creating=action == "ADD")
            self._labels()
            return
        self._need("PROPERTIES")
        if action in ("ADD", "DROP"):
            self._if_exists(creating=action == "ADD")
        item = {"DROP": self._name, "RENAME": self._rename_property}.get(
            action, self._property_definition
        )
        self._enclosed("{", "}", item)

    def _alter_type_definition(self) -> None:
        action = self._need("ADD", "DROP", "RENAME", "ALTER")
        kind = self._need(*_ELEMENT_KINDS)
        self._take("TYPE")
        if action in ("ADD", "DROP"):
            self._if_exists(creating=action == "ADD")
        self._name()
        if action == "ADD":
            self._type_pattern(kind)
        elif action == "RENAME":
            self._need("TO")
            self._name()
        elif action == "ALTER":
            self._alter_type_op(self._need("ADD", "DROP", "MODIFY", "RENAME"))
            while operation := self._take("ADD", "DROP", "MODIFY", "RENAME"):
                self._alter_type_op(operation)

    def _for_graph(self) -> None:
        if self._take("FOR"):
            self._take("GRAPH")
            self._catalog_name()

    def _index_field(self) -> None:
        self._name()
        self._take("ASC", "ASCENDING", "DESC", "DESCENDING")

    def _vector_index(self) -> None:
        while self._take("&"):
            self._name()
        self._need("::")
        self._name()
        self._need("OPTIONS")
        seen: set[str] = set()

        def option() -> None:
            key = self._need(
                "DIM",
                "TYPE",
                "METRIC",
                "NLIST",
                "TRAINSIZE",
                "MAXDEGREE",
                "EFCONSTRUCTION",
                "CAPACITY",
            )
            if key in seen:
                raise _Rejected
            seen.add(key)
            self._need(":")
            self._need(*{"TYPE": ("IVF", "HNSW"), "METRIC": ("L2", "IP")}.get(key, (_INT,)))

        self._enclosed("{", "}", option)
        if "DIM" not in seen:
            raise _Rejected

    def _index(self, action: str, kind: str | None = None) -> None:
        self._if_exists(creating=action == "CREATE")
        self._name()
        if action == "CREATE":
            self._need("ON")
            self._need(*_ELEMENT_KINDS)
            self._take("TYPE")
            self._name()
            if kind == "VECTOR":
                self._vector_index()
            else:
                self._enclosed("(", ")", self._index_field)
        self._for_graph()

    def _ttl_part(self) -> None:
        self._name()
        self._need(":")
        self._take("+", "-")
        self._need(_INT)

    def _ttl(self, action: str) -> None:
        self._need("ON")
        self._need("EDGE", "RELATIONSHIP")
        self._take("TYPE")
        self._name()
        if action != "DROP":
            self._need("(")
            self._name()
            self._need(")")
            self._need("DURATION")
            self._need("(")
            if not self._take(*_STRINGS):
                self._take("RECORD")
                self._enclosed("{", "}", self._ttl_part)
            self._need(")")
        self._for_graph()

    def _ddl(self) -> None:
        action = self._need("CREATE", "DROP", "ALTER", "RENAME")
        kind = self._take("NORMAL", "VECTOR") if action == "CREATE" else None
        if kind or (action in ("CREATE", "DROP") and self._peek() == "INDEX"):
            self._need("INDEX")
            self._index(action, kind)
        elif action != "RENAME" and self._take("TTL"):
            self._ttl(action)
        elif action in ("CREATE", "DROP") and self._take("SCHEMA"):
            self._if_exists(creating=action == "CREATE")
            self._schema_path()
        else:
            target = self._need("GRAPH", "GRAPH TYPE")
            if action in ("CREATE", "DROP"):
                self._if_exists(creating=action == "CREATE")
            self._catalog_name()
            if action == "RENAME":
                self._need("TO")
                self._catalog_name()
            elif action == "ALTER":
                if target != "GRAPH TYPE":
                    raise _Rejected
                self._enclosed("{", "}", self._alter_type_definition)
            elif action == "CREATE":
                if target == "GRAPH TYPE":
                    self._take("AS")
                    if self._take("COPY"):
                        self._need("OF")
                        self._catalog_name()
                    else:
                        self._enclosed("{", "}", self._type_definition, empty=True)
                else:
                    self._take(*_TYPED)
                    if self._take("GRAPH") or self._peek() == "{":
                        self._enclosed("{", "}", self._type_definition, empty=True)
                    else:
                        self._catalog_name()

    def statement(self) -> Literal["dml", "ddl"]:
        kind: Literal["dml", "ddl"]
        if self._take("USE"):
            self._catalog_name()
            self._dml()
            kind = "dml"
        elif self._peek() in ("INSERT", "MATCH"):
            self._dml()
            kind = "dml"
        else:
            self._ddl()
            kind = "ddl"
        self._take(";")
        self._need(_EOF)
        return kind


def classify_dsh_write(statement: str) -> Literal["dml", "ddl"] | None:
    """Classify a complete allowlisted write, or reject unsupported input."""
    try:
        return _Parser(_lex(statement)).statement()
    except (_Rejected, RecursionError):
        return None
