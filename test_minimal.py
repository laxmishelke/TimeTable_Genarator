from flask import Flask
app = Flask(__name__)

@app.route("/")
def hello():
    return "Minimal Flask server is running!"

if __name__ == "__main__":
    print("Starting minimal server on 127.0.0.1:5000...")
    app.run(port=5000)
