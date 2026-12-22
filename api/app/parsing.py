import csv
import re
from datetime import date
from hashlib import sha256
from io import StringIO

HEADERS = {
    "vendas": ["venda_id", "data_venda", "valor_venda"],
    "pagamentos": [
        "pagamento_id",
        "venda_id",
        "data_pagamento",
        "valor_bruto",
        "tarifa",
    ],
    "repasses": ["repasse_id", "pagamento_id", "data_repasse", "valor_liquido"],
}
MAX_BYTES = 1024 * 1024
MAX_ROWS = 1000
MAX_CENTS = 99_999_999_999


class InvalidFile(ValueError):
    def __init__(self, code, message, file=None, line=None, field=None):
        super().__init__(message)
        self.detail = {
            "code": code,
            "message": message,
            "file": file,
            "line": line,
            "field": field,
        }


def fingerprint(files: dict[str, bytes]) -> str:
    return sha256(b"".join(sha256(files[key]).digest() for key in HEADERS)).hexdigest()


def parse_csv(key: str, raw: bytes) -> list[dict]:
    file = f"{key}.csv"
    if len(raw) > MAX_BYTES:
        raise InvalidFile("FILE_SIZE", "O arquivo excede 1 MiB.", file)
    try:
        data = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        line = len(re.findall(rb"\r\n?|\n", exc.object[: exc.start])) + 1
        raise InvalidFile("ENCODING", "Use UTF-8.", file, line) from exc

    reader = csv.reader(StringIO(data, newline=""), strict=True)
    fields = HEADERS[key]
    seen = {field: set() for field in fields if field.endswith("_id")}
    rows = []
    line = 1
    try:
        if [s.strip() for s in next(reader, [])] != fields:
            raise InvalidFile(
                "HEADER", "Cabeçalho esperado: " + ",".join(fields), file, 1
            )
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                return rows
            if len(rows) >= MAX_ROWS:
                raise InvalidFile("ROWS", "Máximo de 1.000 registros.", file, line)
            if len(cells) != len(fields):
                field = fields[len(cells)] if len(cells) < len(fields) else None
                raise InvalidFile(
                    "COLUMNS", "Quantidade de campos incorreta.", file, line, field
                )
            row = {}
            for field, cell in zip(fields, cells, strict=True):
                value = cell.strip()
                if not value:
                    raise InvalidFile(
                        "REQUIRED", "Campo obrigatório.", file, line, field
                    )
                if field in seen:
                    if len(value) > 100 or not value.isprintable():
                        raise InvalidFile(
                            "ID", "Use até 100 caracteres visíveis.", file, line, field
                        )
                    if value in seen[field]:
                        raise InvalidFile(
                            "DUPLICATE",
                            "Identificador ou referência repetida.",
                            file,
                            line,
                            field,
                        )
                    seen[field].add(value)
                    row[field] = value
                elif field.startswith("data_"):
                    try:
                        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                            raise ValueError
                        row[field] = date.fromisoformat(value)
                    except ValueError as exc:
                        raise InvalidFile(
                            "DATE", "Data inválida. Use AAAA-MM-DD.", file, line, field
                        ) from exc
                else:
                    if not re.fullmatch(r"[0-9]+\.[0-9]{2}", value):
                        raise InvalidFile(
                            "MONEY",
                            "Use um valor não negativo com duas casas decimais e ponto.",
                            file,
                            line,
                            field,
                        )
                    digits = value.replace(".", "").lstrip("0") or "0"
                    if len(digits) > 11 or int(digits) > MAX_CENTS:
                        raise InvalidFile(
                            "LIMIT", "Máximo de R$ 999.999.999,99.", file, line, field
                        )
                    row[field] = int(digits)
                    if field in ("valor_venda", "valor_bruto") and not row[field]:
                        raise InvalidFile(
                            "POSITIVE", "Informe um valor positivo.", file, line, field
                        )
            if key == "pagamentos" and row["tarifa"] > row["valor_bruto"]:
                raise InvalidFile(
                    "FEE", "Tarifa maior que o bruto.", file, line, "tarifa"
                )
            rows.append(row)
    except csv.Error as exc:
        raise InvalidFile("CSV", "Estrutura CSV inválida.", file, line) from exc


def parse_batch(files: dict[str, bytes]) -> dict[str, list[dict]]:
    rows = {key: parse_csv(key, files[key]) for key in HEADERS}
    if not any(rows.values()):
        raise InvalidFile("EMPTY", "Inclua pelo menos um registro no lote.")
    return rows
