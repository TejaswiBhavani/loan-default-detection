from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from . import features as f


def _email(value: str) -> str:
    value = value.strip().lower()
    name, at, domain = value.rpartition("@")
    if not at or not name or "." not in domain.strip(".") or any(c.isspace() for c in value) or "@" in name:
        raise ValueError("Enter an email address, like name@example.com")
    return value


def _one_of(options, label):
    def check(value: str) -> str:
        if value not in options:
            raise ValueError(f"{label} must be one of: {', '.join(options)}")
        return value

    return check


Email = Annotated[str, Field(max_length=254), AfterValidator(_email)]
Password = Annotated[str, Field(min_length=8, max_length=200)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Whole = Annotated[int, BeforeValidator(lambda v: round(v) if isinstance(v, float) else v)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class SignUp(Input):
    name: Name
    email: Email
    password: Password


class SignIn(Input):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class Loan(Input):
    credit_score: Whole = Field(ge=300, le=850)
    income: float = Field(ge=1000, le=100_000_000)
    amount: float = Field(ge=500, le=40_000)
    dti: float = Field(ge=0, le=100)
    employment: Annotated[str, AfterValidator(_one_of([*f.EMPLOYMENT, f.NOT_STATED], "Time in current job"))] = f.NOT_STATED
    home: Annotated[str, AfterValidator(_one_of(f.HOME, "Home"))]
    purpose: Annotated[str, AfterValidator(_one_of(list(f.PURPOSES), "Purpose"))]


class NewAssessment(Loan):
    applicant: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Decision(Input):
    decision: Literal["approved", "declined"] | None
    note: str = Field("", max_length=1000)


class Profile(Input):
    name: Name | None = None
    low_below: int | None = Field(None, ge=5, le=60)
    high_from: int | None = Field(None, ge=6, le=60)


class NewPassword(Input):
    current: str = Field(max_length=200)
    new: Password


class DeleteAccount(Input):
    password: str = Field("", max_length=200)


class Keep(Input):
    """Turns a guest into a real account, with everything the guest did."""

    name: Name
    email: Email
    password: Password
