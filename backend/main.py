
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, Numeric
from sqlalchemy.orm import declarative_base, sessionmaker
from decimal import Decimal

import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///./accounting.db"
)

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(DATABASE_URL)
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

app = FastAPI(
    title="نظام مهند غلاب المحاسبي",
    description="نظام محاسبي متعدد الشركات",
    version="0.1.0"
)


class Company(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)


class Account(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"))
    code = Column(String(30), nullable=False)
    name = Column(String(200), nullable=False)


class Journal(Base):
    __tablename__ = "journals"
    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"))
    description = Column(String(500))


class JournalLine(Base):
    __tablename__ = "journal_lines"
    id = Column(Integer, primary_key=True)
    journal_id = Column(Integer, ForeignKey("journals.id"))
    account_id = Column(Integer, ForeignKey("accounts.id"))
    debit = Column(Numeric(18, 2), default=0)
    credit = Column(Numeric(18, 2), default=0)


Base.metadata.create_all(bind=engine)


class CompanyInput(BaseModel):
    name: str


class AccountInput(BaseModel):
    company_id: int
    code: str
    name: str


class JournalLineInput(BaseModel):
    account_id: int
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")


class JournalInput(BaseModel):
    company_id: int
    description: str
    lines: list[JournalLineInput]


@app.get("/")
def home():
    return {
        "system": "نظام مهند غلاب المحاسبي",
        "status": "running",
        "currency": "YER"
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/companies")
def create_company(data: CompanyInput):
    db = SessionLocal()
    try:
        company = Company(name=data.name)
        db.add(company)
        db.commit()
        db.refresh(company)
        return {"id": company.id, "name": company.name}
    finally:
        db.close()


@app.post("/accounts")
def create_account(data: AccountInput):
    db = SessionLocal()
    try:
        company = db.get(Company, data.company_id)
        if not company:
            raise HTTPException(404, "الشركة غير موجودة")

        account = Account(
            company_id=data.company_id,
            code=data.code,
            name=data.name
        )
        db.add(account)
        db.commit()
        db.refresh(account)
        return {"id": account.id, "name": account.name}
    finally:
        db.close()


@app.post("/journals")
def create_journal(data: JournalInput):
    db = SessionLocal()
    try:
        company = db.get(Company, data.company_id)
        if not company:
            raise HTTPException(404, "الشركة غير موجودة")

        if len(data.lines) < 2:
            raise HTTPException(400, "القيد يحتاج حسابين على الأقل")

        debit_total = sum((x.debit for x in data.lines), Decimal("0"))
        credit_total = sum((x.credit for x in data.lines), Decimal("0"))

        if debit_total <= 0 or debit_total != credit_total:
            raise HTTPException(400, "القيد غير متوازن")

        for line in data.lines:
            account = db.get(Account, line.account_id)
            if not account or account.company_id != data.company_id:
                raise HTTPException(400, "حساب غير صحيح")
            if line.debit < 0 or line.credit < 0:
                raise HTTPException(400, "المبالغ لا تقبل القيم السالبة")
            if line.debit > 0 and line.credit > 0:
                raise HTTPException(400, "لا تجمع المدين والدائن في سطر واحد")

        journal = Journal(
            company_id=data.company_id,
            description=data.description
        )
        db.add(journal)
        db.flush()

        for line in data.lines:
            db.add(JournalLine(
                journal_id=journal.id,
                account_id=line.account_id,
                debit=line.debit,
                credit=line.credit
            ))

        db.commit()
        return {
            "journal_id": journal.id,
            "debit": str(debit_total),
            "credit": str(credit_total),
            "status": "posted"
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@app.get("/trial-balance/{company_id}")
def trial_balance(company_id: int):
    db = SessionLocal()
    try:
        company = db.get(Company, company_id)
        if not company:
            raise HTTPException(404, "الشركة غير موجودة")

        accounts = db.query(Account).filter(
            Account.company_id == company_id
        ).all()

        result = []
        for account in accounts:
            lines = db.query(JournalLine).join(
                Journal,
                JournalLine.journal_id == Journal.id
            ).filter(
                Journal.company_id == company_id,
                JournalLine.account_id == account.id
            ).all()

            debit = sum((x.debit or Decimal("0") for x in lines), Decimal("0"))
            credit = sum((x.credit or Decimal("0") for x in lines), Decimal("0"))

            result.append({
                "account": account.name,
                "code": account.code,
                "debit": str(debit),
                "credit": str(credit)
            })

        return result
    finally:
        db.close()
