
from flask import Flask, jsonify

app = Flask(__name__)

app.config["SECRET_KEY"] = "ao-dai-store-secret-key"


@app.route("/")
def home():
    return """
    <h1>QUẢN LÝ CỬA HÀNG ÁO DÀI</h1>
    <p>Website đang hoạt động!</p>
    """


@app.route("/health")
def health():
    return jsonify({
        "status": "success",
        "message": "Website quản lý áo dài đang hoạt động"
    })


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )
