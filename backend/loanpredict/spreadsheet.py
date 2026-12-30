"""Reads uploaded CSV files forgivingly, and writes safe ones."""

import csv
import io
import re

from pydantic import ValidationError

from . import features as f
from .schemas import Loan

# Accepted headings, compared without spaces, case or punctuation. The first is the one the template uses.
COLUMNS = {
    "applicant": ["applicant", "name", "applicantname", "reference", "id"],
    "credit_score": ["creditscore", "fico", "ficon", "score"],
    "income": ["income", "annualincome", "revenue", "annualinc"],
    "amount": ["amount", "loanamount", "loanamnt"],
    "dti": ["dti", "dtin", "debttoincome", "debttoincomeratio"],
    "employment": ["employment", "emplength", "employmentlength", "timeinjob", "yearsinjob", "experience"],
    "home": ["home", "homeownership", "homeownershipn", "homeownershipstatus"],
    "purpose": ["purpose", "loanpurpose"],
    "outcome": ["outcome", "default"],
}
REQUIRED = ["credit_score", "income", "amount", "dti", "home", "purpose"]
LABELS = {
    "credit_score": "Credit score",
    "income": "Income",
    "amount": "Loan amount",
    "dti": "Debt-to-income",
    "employment": "Time in job",
    "home": "Home",
    "purpose": "Purpose",
}

_plain = re.compile(r"[^a-z0-9]")
_PURPOSES = {_plain.sub("", text.lower()): key for key, label in f.PURPOSES.items() for text in (key, label)}
_PURPOSES |= {"creditcardrefinancing": "credit_card", "homeimprovement": "home_improvement", "business": "small_business", "auto": "car"}


class BadFile(ValueError):
    pass


def _number(text: str) -> float:
    return float(re.sub(r"[$€£₹%,\s]", "", text))


def _employment(text: str) -> str:
    text = text.strip().lower()
    if text in ("", "ni", "n/a", "na", "none", "not stated", "unknown"):
        return f.NOT_STATED
    if text.startswith("<"):
        return f.EMPLOYMENT[0]
    found = re.match(r"(\d+(\.\d+)?)\s*(\+|years?|yrs?|y)?", text)
    if not found:
        raise ValueError
    return f.EMPLOYMENT[min(int(float(found[1])), 10)]


def _purpose(text: str) -> str:
    return _PURPOSES[_plain.sub("", text.lower())]


def _outcome(text: str) -> str | None:
    return {"1": "Defaulted", "defaulted": "Defaulted", "default": "Defaulted", "0": "Repaid", "repaid": "Repaid", "fullypaid": "Repaid"}.get(
        _plain.sub("", text.lower())
    )


CONVERT = {
    "credit_score": _number,
    "income": _number,
    "amount": _number,
    "dti": _number,
    "employment": _employment,
    "home": lambda t: {"any": "Other", "none": "Other"}.get(t.strip().lower(), t.strip().capitalize()),
    "purpose": _purpose,
}
HINTS = {"employment": "use years, such as 3 or 10+", "purpose": "use one of: " + ", ".join(f.PURPOSES)}


def read(content: bytes, max_rows: int) -> tuple[list[dict], list[dict]]:
    """Returns the good loans, and for each bad row its line number and what is wrong with it."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    if "\0" in text:
        raise BadFile("This is not a CSV file. In Excel, choose Save As and then CSV.")
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        header = [_plain.sub("", h.lower()) for h in next(reader, [])]
        where = {key: next((header.index(n) for n in names if n in header), None) for key, names in COLUMNS.items()}
        missing = [LABELS[key] for key in REQUIRED if where[key] is None]
        if missing:
            raise BadFile(f"The first line must name the columns. Missing: {', '.join(missing)}. Download the template to see an example.")
        good, bad = [], []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            if len(good) + len(bad) >= max_rows:
                raise BadFile(f"The file has more than {max_rows:,} loans. Split it into smaller files.")
            cells = {key: row[i].strip() if i is not None and i < len(row) else "" for key, i in where.items()}
            line, problems, values = reader.line_num, [], {}
            for key, convert in CONVERT.items():
                if not cells[key] and key != "employment":
                    problems.append(f"{LABELS[key]} is empty")
                    continue
                try:
                    values[key] = convert(cells[key])
                except (ValueError, KeyError, IndexError):
                    problems.append(f"{LABELS[key]} “{cells[key][:30]}” is not understood" + (f"; {HINTS[key]}" if key in HINTS else ""))
            if not problems:
                try:
                    loan = Loan(**values).model_dump()
                except ValidationError as error:
                    problems = [f"{LABELS[str(e['loc'][0])]}: {message(e)}" for e in error.errors()]
            if problems:
                bad.append({"line": line, "applicant": cells["applicant"][:120], "problem": ". ".join(problems)})
            else:
                good.append({**loan, "applicant": cells["applicant"][:120] or f"Loan {len(good) + len(bad) + 1}", "outcome": _outcome(cells["outcome"])})
    except csv.Error as error:
        raise BadFile(f"The file could not be read: {error}") from error
    if not good and not bad:
        raise BadFile("The file has no loans in it, only column names.")
    return good, bad


def message(error: dict) -> str:
    """Pydantic's messages, in plainer words."""
    context, kind = error.get("ctx", {}), error["type"]
    if kind == "greater_than_equal":
        return f"must be at least {context['ge']:,}"
    if kind == "less_than_equal":
        return f"must be at most {context['le']:,}"
    if kind == "string_too_short":
        return "is required" if context["min_length"] == 1 else f"must have at least {context['min_length']} characters"
    if kind == "string_too_long":
        return f"must have at most {context['max_length']} characters"
    if kind == "missing":
        return "is required"
    if kind == "value_error":
        return str(context["error"])
    if kind.startswith(("float", "int", "finite")):
        return "must be a number"
    return error["msg"]


def write(header: list[str], rows) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        # A spreadsheet would run text that starts like this as a formula.
        writer.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v for v in row])
    return "\ufeff" + out.getvalue()
