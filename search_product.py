# Danh sach san pham
products = [
    {"id": "SP01", "name": "Ao dai lua truyen thong", "price": 850000},
    {"id": "SP02", "name": "Ao dai cach tan", "price": 650000},
    {"id": "SP03", "name": "Ao dai ren", "price": 950000},
    {"id": "SP04", "name": "Ao dai tay phong", "price": 720000},
    {"id": "SP05", "name": "Ao dai cuoi", "price": 1500000},
    {"id": "SP06", "name": "Ao dai lua cao cap", "price": 1200000}
]


# Tim kiem san pham theo ten
def search_product(products, keyword):
    result = []

    keyword = keyword.strip().lower()

    if not keyword:
        return result

    for product in products:
        if keyword in product["name"].lower():
            result.append(product)

    return result


# Hien thi ket qua tim kiem
def display_products(products):
    if not products:
        print("Khong tim thay san pham!")

    else:
        print("\n--- KET QUA TIM KIEM ---")
        for product in products:
            print("Ma SP:", product["id"])
            print("Ten SP:", product["name"])
            print("Gia:", format(product["price"], ",").replace(",", "."),
                  "VND")
            print("------------------------")


# Chuong trinh chinh
def main():
    print("=== TIM KIEM SAN PHAM ===")

    keyword = input("Nhap ten san pham can tim: ")

    result = search_product(products, keyword)

    display_products(result)


if __name__ == "__main__":
    main()
