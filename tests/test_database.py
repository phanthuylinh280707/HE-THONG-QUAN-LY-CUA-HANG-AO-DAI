
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_spec = importlib.util.spec_from_file_location(
    "add_ao_dai", Path(__file__).with_name("add.ao_dai.py")
)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
Base, AoDai, create_aodai_product = _mod.Base, _mod.AoDai, _mod.create_aodai_product

@pytest.fixture
def session():
    # Tạo cơ sở dữ liệu riêng để kiểm thử
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    TestSession = sessionmaker(bind=engine)
    db = TestSession()

    yield db

    db.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_add_aodai_success(session):
    success, message = create_aodai_product(
        session,
        "AD001",
        "Ao dai truyen thong",
        "Lua",
        "Do",
        "M",
        "500000",
        10,
    )

    assert success is True

    product = session.query(AoDai).filter_by(code="AD001").first()

    assert product is not None
    assert product.name == "Ao dai truyen thong"
    assert product.quantity == 10


def test_add_duplicate_code(session):
    create_aodai_product(
        session, "AD002", "Ao dai 1", "Lua", "Do", "M", 500000, 5
    )

    success, message = create_aodai_product(
        session, "AD002", "Ao dai 2", "Gau", "Xanh", "L", 600000, 3
    )

    assert success is False
    assert session.query(AoDai).filter_by(code="AD002").count() == 1


@pytest.mark.parametrize("price", [0, -100, "abc"])
def test_reject_invalid_price(session, price):
    success, message = create_aodai_product(
        session, "AD003", "Ao dai", "Lua", "Do", "M", price, 5
    )

    assert success is False
    assert session.query(AoDai).filter_by(code="AD003").first() is None


@pytest.mark.parametrize("quantity", [-1, "abc", "1.5"])
def test_reject_invalid_quantity(session, quantity):
    success, message = create_aodai_product(
        session, "AD004", "Ao dai", "Lua", "Do", "M", 500000, quantity
    )

    assert success is False
    assert session.query(AoDai).filter_by(code="AD004").first() is None


def test_reject_empty_product_name(session):
    success, message = create_aodai_product(
        session, "AD005", "   ", "Lua", "Do", "M", 500000, 5
    )

    assert success is False
    assert session.query(AoDai).filter_by(code="AD005").first() is None
