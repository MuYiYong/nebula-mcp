import pytest

from nebula_mcp.dsh_write_policy import classify_dsh_write


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT (:Person {id: 7, name: 'Ada'})",
        'use /demo/g INSERT OR IGNORE (n TYPED Person {id:$id, name:"Ada"});',
        "INSERT OR REPLACE (a @Person {id:1})-[r @Knows {weight:2.5}]->(b @Person {id:2})",
        "INSERT OR UPDATE (a)<-[r:Knows]-(b), (c)~[:Link]~(d)",
        "INSERT (IS Active & Person {}), ({id: 1})",
        "MATCH (n:Person {id: $id}) WHERE n.name IS NOT NULL SET n.name = 'Ada', n IS Active",
        "MATCH (a)-[e:Knows]->(b) FILTER WHERE e.score >= 8 SET e.score = e.score + 1",
        "MATCH (n WHERE n.id IN [1, 2]) WHERE n.active FILTER n.ok DELETE n",
        "USE g MATCH (n @Person) WHERE NOT (n.age < 18 OR n.age IS NULL) DETACH DELETE n",
        "MATCH (n)-[e]-(m) NODETACH DELETE e, n",
        "MATCH (n)->(m) FILTER n.p NOT IN [1, 2] SET n.date=DATE '2026-11-30'",
        'INSERT (:T {"DROP": "CALL dbms(); ", msg: \'-- /*+ GRAPH\'})',
        "INSERT (`DELETE`:\"DROP\" {`CALL`: ['RETURN', 17, true]})",
        "-- leading\rINSERT // comment\n (:Person); /* trailing */ -- CALL ignored",
        "INSERT (:Person)-- not an edge\r\n; // trailing",
        r"""INSERT (:T {p:'a\'b\\c\u0061\U000062', q:"a\"b"})""",
    ],
)
def test_classifies_dml(statement: str) -> None:
    assert classify_dsh_write(statement) == "dml"


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE SCHEMA IF /* marker */ NOT EXISTS /tenant/team",
        "DROP SCHEMA IF EXISTS /tenant/team;",
        (
            "CREATE PROPERTY GRAPH TYPE IF NOT EXISTS /tenant.T AS {"
            "NODE TYPE Person (LABELS Active & Human {id INT64 NOT NULL, name STRING DEFAULT 'Ada',"
            " tags LIST<STRING>, vec VECTOR<3,FLOAT32>, PRIMARY KEY (id)}),"
            "EDGE TYPE Knows (Person)-[:Follows {stamp INT64, MULTIEDGE KEY (stamp)}]->(Person)}"
        ),
        'CREATE GRAPH TYPE "copy" AS COPY OF /tenant.T',
        "CREATE GRAPH IF NOT EXISTS /tenant.G TYPED /tenant.T",
        "CREATE PROPERTY /* gap */ GRAPH mygraph GRAPH {NODE Person ({id INT64 PRIMARY KEY})}",
        "CREATE GRAPH mygraph {}",
        "RENAME GRAPH /tenant.G TO /tenant.H",
        "RENAME GRAPH TYPE a TO b",
        "DROP PROPERTY GRAPH TYPE IF EXISTS /tenant.T",
        "DROP GRAPH IF EXISTS g",
        (
            "ALTER GRAPH TYPE People {ADD NODE TYPE IF NOT EXISTS Person (:Human {id INT64}),"
            "ADD EDGE LINK (Person)~[LABEL Related {}]~(Person), DROP EDGE IF EXISTS E,"
            "RENAME NODE Old TO New, ALTER NODE New ADD LABELS IF NOT EXISTS X & Y DROP LABELS Z"
            " ADD PROPERTIES {age INT32} DROP PROPERTIES IF EXISTS {obsolete}"
            " MODIFY PROPERTIES {age INT64} RENAME PROPERTIES {age TO years}}"
        ),
        "CREATE NORMAL INDEX IF NOT EXISTS ix ON NODE TYPE Person (id DESC, name ASC) FOR GRAPH g",
        "CREATE INDEX ix ON EDGE Follows (stamp) FOR /tenant.g",
        (
            "CREATE VECTOR INDEX ix ON NODE Doc & Doc2::v"
            " OPTIONS {dim:3, type:HNSW, metric:IP, maxDegree:8, efConstruction:20} FOR GRAPH docs"
        ),
        "DROP INDEX IF EXISTS ix FOR GRAPH /tenant.g",
        'CREATE TTL ON EDGE TYPE Knows(stamp) DURATION({"seconds":5, "milliseconds":500}) FOR g',
        "ALTER TTL ON RELATIONSHIP Knows(stamp) DURATION('PT5S') FOR GRAPH g",
        "DROP TTL ON EDGE Knows FOR GRAPH g",
    ],
)
def test_classifies_ddl(statement: str) -> None:
    assert classify_dsh_write(statement) == "ddl"


@pytest.mark.parametrize(
    "statement",
    [
        "",
        ";",
        "-- comment",
        "INSERT",
        "INSERT ()",
        "INSERT (:T)-[]->(:T)",
        "INSERT OR NOTHING (:T)",
        "INSERT (RETURN)",
        'INSERT ("n":T)',
        "MATCH (n) RETURN n",
        "DELETE n",
        "SET n.p = 1",
        "MATCH (n) SET n = 1",
        "MATCH (n) SET n.p += 1",
        "MATCH (n) SET n.p = 2 ^ 3",
        "MATCH (n) DELETE n.p",
        "MATCH (n) WHERE n.p != 1 DELETE n",
        "MATCH (a)-->(b)\nDELETE a",
        "MATCH (n) MATCH (m) SET n.p = 1",
        "MATCH (n) FILTER CALL dbms.run() DELETE n",
        "INSERT (:T {value: foo()})",
        "INSERT (:T {value: a.member()})",
        "INSERT (:T {value: n -> n + 1})",
        "INSERT (:T {value: [1,CALL f()]})",
        "INSERT (:T {value: EXISTS {MATCH (n) DELETE n}})",
        "INSERT (:T {value: VALUE {CALL foo() RETURN 1}})",
        "INSERT (:T {value: GRAPH {USE g MATCH (n) DELETE n}})",
        "INSERT (:T {value: RECORD {k: f()}})",
        "INSERT (:T {unparsed (1)})",
        "CALL { INSERT (:T) }",
        "CALL dbms.foo()",
        "CREATE PROCEDURE p() { INSERT (:T) }",
        "CREATE FUNCTION p() RETURNS INT LANGUAGE CPP 'whatever'",
        "GRANT ALL TO u",
        "REVOKE ROLE u",
        "CREATE USER u",
        "DROP ROLE r",
        "ALTER CONFIG foo = 1",
        "SESSION SET GRAPH g",
        "SESSION RESET",
        "EXPLAIN DROP GRAPH g",
        "PROFILE INSERT (:T)",
        "USE g",
        "USE g CREATE GRAPH g2 T",
        "USE g; INSERT (:T)",
        "USE g USE g2 INSERT (:T)",
        "CREATE GRAPH g",
        "CREATE GRAPH g OF T",
        "ALTER GRAPH g {DROP NODE T}",
        "CREATE TEMPORARY GRAPH #g T",
        "CREATE GRAPH TYPE T AS LIKE g",
        "CREATE GRAPH TYPE T AS {NODE n (...)}",
        "CREATE GRAPH TYPE T AS {DROP GRAPH g}",
        "CREATE GRAPH TYPE T {NODE n ({p INT DEFAULT f()})}",
        "CREATE GRAPH TYPE T {NODE n ({p UNKNOWN})}",
        "CREATE GRAPH TYPE T {EDGE e (a)-[{p INT}]->(b)} DROP GRAPH g",
        "ALTER GRAPH TYPE T {}",
        "ALTER GRAPH TYPE T {ADD NODE n ({x INT}); DROP NODE m}",
        "ALTER GRAPH TYPE T {ALTER NODE n ADD PROPERTIES {x INT} CALL something()}",
        "CREATE GRAPH TYPE T {NODE n ({p LIST <INT>})}",
        "CREATE INDEX ix ON NODE T ()",
        "CREATE VECTOR INDEX ix ON NODE T::v OPTIONS {type:IVF}",
        "CREATE VECTOR INDEX ix ON NODE T::v OPTIONS {dim:2, dim:3}",
        "CREATE VECTOR INDEX ix ON NODE T::v OPTIONS {dim:3, bad:1}",
        "CREATE VECTOR INDEX ix ON NODE T::v OPTIONS {dim:foo()}",
        "CREATE TTL ON NODE T(stamp) DURATION('PT5S') FOR g",
        "CREATE TTL ON EDGE T(stamp) DURATION(foo()) FOR g",
        'CREATE TTL ON EDGE T(stamp) DURATION({"seconds": foo()})',
        "CREATE TTL ON EDGE T(stamp) DURATION('PT5S', 'PT1S')",
        "CREATE TTL ON EDGE T(stamp) DURATION({})",
        "DROP TTL ON EDGE T(stamp)",
        "INSERT /*+ leading hint */ (:T)",
        "INSERT (:T) /*+ trailing hint */",
        "INSERT (:T); /*+ after semicolon */",
        "INSERT (:T) /* unterminated",
        "INSERT (:T) /* non-nesting /* inner */ DROP GRAPH g */",
        "INSERT (:T)-- line comment\rDROP GRAPH g",
        "INSERT (:T)// line comment\nCALL f()",
        "USE property -- graph INSERT (n)\n INSERT (:T)",
        "MATCH (n) WHERE n.p IS -- null DELETE n\n NULL DELETE n",
        "INSERT (:T {p: 'unterminated})",
        'INSERT (:T {p: "unterminated})',
        "INSERT (`unterminated:T)",
        "INSERT (:T {p: X'43414C4C'})",
        r"INSERT (:T {p:'unknown\q'})",
        r"INSERT (:T {p:'bad\u0XX0'})",
        r"INSERT (:T {p:'short\U00061'})",
        r"INSERT (:T {p:'invalid\U110000'})",
        r"INSERT (:T {p:'surrogate\uD800'})",
        r"INSERT (`bad\`tick`:T)",
        "INSERT (``:T)",
        r"INSERT (:T {p:'literal\\'}); DROP GRAPH g",
        "INSERT\u00a0(:T)",
        "INSERT (:T);\x00",
        "INSERT (:T);\ud800",
        "INSERT (:T {p: $})",
        "INSERT (:T {p: 0x1})",
        "INSERT (:T {p: 1m})",
        "INSERT (IS nullPrefix)",
        "CREATE PROPERTY GRAPHTYPE t T",
        "CREATE GRAPH TYPE t COPY OF",
        "MATCH (n)- [e] ->(m) DELETE n",
        "INSERT (:T)-[:E] ->(:V)",
    ],
)
def test_rejects_unsupported_or_malformed_input(statement: str) -> None:
    assert classify_dsh_write(statement) is None


@pytest.mark.parametrize("prefix", ["INSERT (:T)", "MATCH (n) DELETE n", "DROP GRAPH g"])
@pytest.mark.parametrize("separator", [";", " ", " /* gap */\r\n"])
@pytest.mark.parametrize(
    "suffix", ["INSERT (:Z)", "SET n.p = 1", "GRANT ALL TO u", "USE g", "CALL f()", "RETURN 1"]
)
def test_rejects_second_primitive(prefix: str, separator: str, suffix: str) -> None:
    assert classify_dsh_write(f"{prefix}{separator}{suffix}") is None


def test_rejects_multiple_semicolons() -> None:
    assert classify_dsh_write("INSERT (:T); /* gap */;") is None


@pytest.mark.parametrize(
    "statement",
    [
        " " * 65_537 + "INSERT (:T)",
        "INSERT " + ",".join(["(:T)"] * 2_000),
        "INSERT (:T {value: " + "[" * 150 + "1" + "]" * 150 + "})",
        "CREATE GRAPH TYPE T {NODE N ({prop " + "LIST<" * 150 + "INT" + ">" * 150 + "})}",
    ],
)
def test_rejects_excessive_resource_use(statement: str) -> None:
    assert classify_dsh_write(statement) is None
