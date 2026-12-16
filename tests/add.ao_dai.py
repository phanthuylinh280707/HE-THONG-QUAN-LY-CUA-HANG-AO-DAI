from decimal import Decimal, InvalidOperation
import click
from sqlalchemy import Column, Integer, Numeric, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class AoDai(Base):
    __tablename__ = "aodai_products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, nullable=False)
    name = Column(String(120), nullable=False)
    material = Column(String(60), nullable=False, default="Lụa")
    color = Column(String(50), nullable=False)
    size = Column(String(20), nullable=False, default="M")
    price = Column(Numeric(12, 2), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)


# Mặc định tạo file SQLite cục bộ để test riêng trên máy;
# khi ghép với database chung của nhóm thì đổi chuỗi kết nối hoặc dùng chung session/engine.
ENGINE = create_engine("sqlite:///aodai_dev.db", echo=False)
SessionLocal = sessionmaker(bind=ENGINE)
Base.metadata.create_all(ENGINE)


def parse_price(raw_price):
    try:
        price = Decimal(str(raw_price).strip())
    except (InvalidOperation, ValueError):
        return None
    if price <= 0:
        return None
    return price


def parse_quantity(raw_quantity):
    try:
        qty = int(str(raw_quantity).strip())
    except ValueError:
        return None
    if qty < 0:
        return None
    return qty


def create_aodai_product(session, code, name, material, color, size, price, quantity):
    clean_code = str(code).strip().upper()
    clean_name = str(name).strip()
    clean_material = str(material).strip()
    clean_color = str(color).strip()
    clean_size = str(size).strip().upper()

    if not clean_code or not clean_name:
        return False, "Mã áo dài và tên sản phẩm không được để trống!"

    if not clean_color:
        return False, "Màu sắc áo dài không được để trống!"

    parsed_price = parse_price(price)
    if parsed_price is None:
        return False, "Giá bán phải là số lớn hơn 0!"

    parsed_quantity = parse_quantity(quantity)
    if parsed_quantity is None:
        return False, "Số lượng tồn phải là số nguyên không âm!"

    existing = session.query(AoDai).filter_by(code=clean_code).first()
    if existing:
        return False, f"Mã áo dài '{clean_code}' đã tồn tại!"

    product = AoDai(
        code=clean_code,
        name=clean_name,
        material=clean_material or "Lụa",
        color=clean_color,
        size=clean_size or "M",
        price=parsed_price,
        quantity=parsed_quantity,
    )

    try:
        session.add(product)
        session.commit()
        return True, f"Đã thêm áo dài [{product.code}] {product.name} - Giá: {product.price} VNĐ - SL: {product.quantity}"
    except Exception as exc:
        session.rollback()
        return False, f"Lỗi khi lưu cơ sở dữ liệu: {exc}"


@click.command("add-aodai")
@click.option("--code", prompt="Mã áo dài", help="Mã sản phẩm áo dài")
@click.option("--name", prompt="Tên mẫu áo dài", help="Tên sản phẩm áo dài")
@click.option("--material", default="Lụa", show_default=True, prompt="Chất liệu", help="Chất liệu vải")
@click.option("--color", prompt="Màu sắc", help="Màu sắc áo dài")
@click.option("--size", default="M", show_default=True, prompt="Size", help="Kích thước (S, M, L, XL, Free)")
@click.option("--price", prompt="Giá bán (VNĐ)", help="Giá bán sản phẩm")
@click.option("--quantity", default=1, show_default=True, prompt="Số lượng tồn", help="Số lượng tồn kho")
def add_aodai_cmd(code, name, material, color, size, price, quantity):
    """Thêm sản phẩm áo dài mới."""
    session = SessionLocal()
    try:
        _, message = create_aodai_product(
            session=session,
            code=code,
            name=name,
            material=material,
            color=color,
            size=size,
            price=price,
            quantity=quantity,
        )
        click.echo(message)
    finally:
        session.close()


if __name__ == "__main__":
    add_aodai_cmd()