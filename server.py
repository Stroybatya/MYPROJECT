from http.server import BaseHTTPRequestHandler, HTTPServer
import json, sqlite3, datetime
import urllib.parse
import csv
from io import StringIO
import os

db = sqlite3.connect("database.db", check_same_thread=False)
cur = db.cursor()

# Создаем таблицы
cur.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
cur.execute("DROP TABLE IF EXISTS products")
cur.execute("CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, price REAL, category TEXT, image TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS order_items(order_id INTEGER, product_id INTEGER, qty INTEGER)")

# Добавляем колонку is_admin, если её нет
try:
    cur.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER DEFAULT 0")
except sqlite3.OperationalError:
    pass

# Каталог товаров с категориями и путями к изображениям
products = [
    # Ноутбуки
    (1, "Ноутбук Apple MacBook Air 13 M1", 89990, "Ноутбуки", "/images/macbook.jpg"),
    (2, "Игровой ноутбук MSI Katana GF76", 129990, "Ноутбуки", "/images/msi.jpg"),
    (3, "Ноутбук Lenovo IdeaPad 3", 45990, "Ноутбуки", "/images/lenovo.jpg"),
    
    # Мониторы
    (4, "Монитор Samsung 27\" 144Hz", 22990, "Мониторы", "/images/samsung_monitor.jpg"),
    (5, "Монитор Xiaomi 34\" UltraWide", 32990, "Мониторы", "/images/xiaomi_monitor.jpg"),
    
    # Мыши
    (6, "Мышь Logitech G502 Hero", 4990, "Мыши", "/images/logitech_mouse.jpg"),
    (7, "Мышь Razer DeathAdder V2", 5990, "Мыши", "/images/razer_mouse.jpg"),
    
    # Клавиатуры
    (8, "Клавиатура HyperX Alloy Origins", 7990, "Клавиатуры", "/images/hyperx_keyboard.jpg"),
    (9, "Клавиатура Logitech G915 TKL", 18990, "Клавиатуры", "/images/logitech_keyboard.jpg"),
    
    # Наушники
    (10, "Наушники HyperX Cloud II", 8990, "Наушники", "/images/hyperx_headphones.jpg"),
    (11, "Наушники Sony WH-1000XM5", 27990, "Наушники", "/images/sony_headphones.jpg"),
    
    # Комплектующие
    (12, "Процессор Intel Core i5-12400F", 15990, "Комплектующие", "/images/intel_cpu.jpg"),
    (13, "Видеокарта NVIDIA RTX 3060", 35990, "Комплектующие", "/images/rtx3060.jpg"),
    (14, "SSD Samsung 980 1TB", 8990, "Комплектующие", "/images/ssd.jpg"),
    (15, "Оперативная память Kingston 16GB", 4990, "Комплектующие", "/images/ram.jpg"),
    
    # Смартфоны
    (16, "Смартфон Samsung Galaxy S23", 79990, "Смартфоны", "/images/samsung_phone.jpg"),
    (17, "Смартфон iPhone 14 Pro", 99990, "Смартфоны", "/images/iphone.jpg"),
    
    # Аксессуары
    (18, "Умные часы Apple Watch SE", 24990, "Аксессуары", "/images/apple_watch.jpg"),
    (19, "Наушники Apple AirPods Pro", 19990, "Аксессуары", "/images/airpods.jpg"),
    (20, "Веб-камера Logitech C920", 6990, "Аксессуары", "/images/webcam.jpg")
]

# Вставляем товары
for p in products:
    cur.execute("INSERT OR IGNORE INTO products VALUES(?,?,?,?,?)", p)

# Проверяем, существует ли уже admin
cur.execute("SELECT * FROM users WHERE username=?", ("admin",))
admin_exists = cur.fetchone()

if not admin_exists:
    cur.execute("INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)", 
               ("admin", "admin123", 1))
else:
    cur.execute("UPDATE users SET is_admin = 1 WHERE username = ?", ("admin",))

db.commit()

class Server(BaseHTTPRequestHandler):

    def do_GET(self):
        print(f"GET запрос: {self.path}")
        
        if self.path == "/": 
            self.page("index.html")
        elif self.path == "/login": 
            self.page("login.html")
        elif self.path == "/register": 
            self.page("register.html")
        elif self.path == "/history": 
            self.page("history.html")
        elif self.path == "/cart": 
            self.page("cart.html")
        elif self.path == "/profile": 
            self.page("profile.html")
        elif self.path == "/admin": 
            self.page("admin.html")
        elif self.path == "/style.css": 
            self.file("style.css","text/css")
        elif self.path.startswith("/images/"):
            self.serve_image(self.path)
        elif self.path.startswith("/icons/"):
            self.serve_icon(self.path)
        elif self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        
        elif self.path == "/check-auth":
            self.check_auth()
        
        elif self.path == "/client_stats":
            uid = self.user()
            if not uid:
                self.json({"error": "not logged in"})
                return
            
            cur.execute("SELECT username, id, created_at, is_admin FROM users WHERE id=?", (uid,))
            user = cur.fetchone()
            
            if not user:
                self.json({"error": "user not found"})
                return
            
            reg_date = user[2] if user[2] else "Нет данных"
            
            cur.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (uid,))
            orders_count = cur.fetchone()[0]
            
            cur.execute("""
            SELECT COALESCE(SUM(products.price * order_items.qty), 0)
            FROM orders
            LEFT JOIN order_items ON orders.id = order_items.order_id
            LEFT JOIN products ON products.id = order_items.product_id
            WHERE orders.user_id=?
            """, (uid,))
            total_spent = cur.fetchone()[0]
            
            # считаем сумму quantity
            cur.execute("""
            SELECT products.name, SUM(order_items.qty) as total_qty
            FROM order_items
            JOIN products ON products.id = order_items.product_id
            JOIN orders ON orders.id = order_items.order_id
            WHERE orders.user_id=?
            GROUP BY products.id
            ORDER BY total_qty DESC
            LIMIT 1
            """, (uid,))
            favorite = cur.fetchone()
            
            self.json({
                "username": user[0],
                "user_id": user[1],
                "reg_date": reg_date,
                "orders_count": orders_count,
                "total_spent": total_spent,
                "favorite_product": favorite[0] if favorite else "Нет данных",
                "is_admin": user[3] if len(user) > 3 else 0
            })
        
        elif self.path == "/products":
            uid = self.user()
            if not uid:
                self.json({"error":"login"})
                return
            cur.execute("SELECT * FROM products")
            self.json(cur.fetchall())
        
        elif self.path == "/categories":
            uid = self.user()
            if not uid:
                self.json({"error":"login"})
                return
            cur.execute("SELECT DISTINCT category FROM products ORDER BY category")
            categories = cur.fetchall()
            self.json([c[0] for c in categories])
        
        elif self.path == "/products_by_category":
            uid = self.user()
            if not uid:
                self.json({"error":"login"})
                return
            
            query = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(query)
            category = params.get('category', [None])[0]
            
            if category:
                cur.execute("SELECT * FROM products WHERE category = ?", (category,))
            else:
                cur.execute("SELECT * FROM products")
            
            self.json(cur.fetchall())
        
        elif self.path == "/history_data":
            uid = self.user()
            if not uid:
                self.json([])
                return
            
            cur.execute("""
            SELECT orders.id, products.name, orders.date, order_items.qty, products.price
            FROM orders
            JOIN order_items ON orders.id=order_items.order_id
            JOIN products ON products.id=order_items.product_id
            WHERE orders.user_id=?
            ORDER BY orders.date DESC, orders.id DESC
            """, (uid,))
            orders = cur.fetchall()
            
            grouped_orders = {}
            for order in orders:
                order_id = order[0]
                if order_id not in grouped_orders:
                    grouped_orders[order_id] = {
                        "date": order[2],
                        "items": [],
                        "total": 0
                    }
                item_total = order[3] * order[4]
                grouped_orders[order_id]["items"].append({
                    "name": order[1],
                    "qty": order[3],
                    "price": order[4],
                    "total": item_total
                })
                grouped_orders[order_id]["total"] += item_total
            
            self.json(grouped_orders)
        
        elif self.path == "/admin/clients":
            uid = self.user()
            if not uid:
                self.json({"error": "not logged in"})
                return
            
            cur.execute("SELECT is_admin FROM users WHERE id=?", (uid,))
            result = cur.fetchone()
            is_admin = result[0] if result else 0
            
            if not is_admin:
                self.json({"error": "access denied"})
                return
            
            cur.execute("""
            SELECT 
                users.id,
                users.username,
                users.created_at,
                COUNT(DISTINCT orders.id) as orders_count,
                COALESCE(SUM(products.price * order_items.qty), 0) as total_spent,
                MIN(orders.date) as first_order,
                MAX(orders.date) as last_order,
                users.is_admin
            FROM users
            LEFT JOIN orders ON users.id = orders.user_id
            LEFT JOIN order_items ON orders.id = order_items.order_id
            LEFT JOIN products ON products.id = order_items.product_id
            GROUP BY users.id
            ORDER BY total_spent DESC
            """)
            
            clients = cur.fetchall()
            self.json(clients)
        
        elif self.path.startswith("/admin/user/"):
            uid = self.user()
            if not uid:
                self.json({"error": "not logged in"})
                return
            
            cur.execute("SELECT is_admin FROM users WHERE id=?", (uid,))
            result = cur.fetchone()
            is_admin = result[0] if result else 0
            
            if not is_admin:
                self.json({"error": "access denied"})
                return
            
            user_id = self.path.split("/")[-1]
            
            try:
                user_id = int(user_id)
            except:
                self.json({"error": "invalid user id"})
                return
            
            cur.execute("SELECT id, username, created_at, is_admin FROM users WHERE id=?", (user_id,))
            user = cur.fetchone()
            
            if not user:
                self.json({"error": "user not found"})
                return
            
            cur.execute("""
            SELECT orders.id, products.name, orders.date, order_items.qty, products.price
            FROM orders
            JOIN order_items ON orders.id=order_items.order_id
            JOIN products ON products.id=order_items.product_id
            WHERE orders.user_id=?
            ORDER BY orders.date DESC, orders.id DESC
            """, (user_id,))
            orders = cur.fetchall()
            
            grouped_orders = {}
            for order in orders:
                order_id = order[0]
                if order_id not in grouped_orders:
                    grouped_orders[order_id] = {
                        "date": order[2],
                        "items": [],
                        "total": 0
                    }
                item_total = order[3] * order[4]
                grouped_orders[order_id]["items"].append({
                    "name": order[1],
                    "qty": order[3],
                    "price": order[4],
                    "total": item_total
                })
                grouped_orders[order_id]["total"] += item_total
            
            cur.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (user_id,))
            orders_count = cur.fetchone()[0]
            
            cur.execute("""
            SELECT COALESCE(SUM(products.price * order_items.qty), 0)
            FROM orders
            JOIN order_items ON orders.id = order_items.order_id
            JOIN products ON products.id = order_items.product_id
            WHERE orders.user_id=?
            """, (user_id,))
            total_spent = cur.fetchone()[0]
            
            self.json({
                "user": {
                    "id": user[0],
                    "username": user[1],
                    "created_at": user[2],
                    "is_admin": user[3]
                },
                "stats": {
                    "orders_count": orders_count,
                    "total_spent": total_spent
                },
                "orders": grouped_orders
            })
        
        elif self.path == "/export/clients":
            uid = self.user()
            if not uid:
                self.json({"error": "not logged in"})
                return
            
            cur.execute("SELECT is_admin FROM users WHERE id=?", (uid,))
            result = cur.fetchone()
            is_admin = result[0] if result else 0
            
            if not is_admin:
                self.json({"error": "access denied"})
                return
            
            cur.execute("""
            SELECT 
                users.id,
                users.username,
                users.created_at,
                COUNT(DISTINCT orders.id) as orders_count,
                COALESCE(SUM(products.price * order_items.qty), 0) as total_spent
            FROM users
            LEFT JOIN orders ON users.id = orders.user_id
            LEFT JOIN order_items ON orders.id = order_items.order_id
            LEFT JOIN products ON products.id = order_items.product_id
            GROUP BY users.id
            """)
            
            clients = cur.fetchall()
            
            output = StringIO()
            writer = csv.writer(output)
            writer.writerow(['ID', 'Логин', 'Дата регистрации', 'Кол-во заказов', 'Сумма покупок'])
            writer.writerows(clients)
            
            self.send_response(200)
            self.send_header('Content-Type', 'text/csv')
            self.send_header('Content-Disposition', 'attachment; filename="clients.csv"')
            self.end_headers()
            self.wfile.write(output.getvalue().encode())
        
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"404 Not Found")

    def serve_image(self, path):
        """Обслуживание изображений из папки images"""
        try:
            image_path = path[1:]  # Убираем первый слеш
            if os.path.exists(image_path):
                with open(image_path, 'rb') as f:
                    content = f.read()
                
                if path.endswith('.jpg') or path.endswith('.jpeg'):
                    content_type = 'image/jpeg'
                elif path.endswith('.png'):
                    content_type = 'image/png'
                elif path.endswith('.gif'):
                    content_type = 'image/gif'
                else:
                    content_type = 'image/jpeg'
                
                self.send_response(200)
                self.send_header('Content-Type', content_type)
                self.end_headers()
                self.wfile.write(content)
            else:
                # Отправляем заглушку
                if os.path.exists("images/placeholder.jpg"):
                    with open("images/placeholder.jpg", 'rb') as f:
                        content = f.read()
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/jpeg')
                    self.end_headers()
                    self.wfile.write(content)
                else:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(b"Image not found")
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(str(e).encode())

    def serve_icon(self, path):
        """Обслуживание иконок из папки icons"""
        try:
            icon_path = path[1:]  # Убираем первый слеш
            if os.path.exists(icon_path):
                with open(icon_path, 'rb') as f:
                    content = f.read()
                
                if path.endswith('.png'):
                    content_type = 'image/png'
                else:
                    content_type = 'image/png'
                
                self.send_response(200)
                self.send_header('Content-Type', content_type)
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Icon not found")
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(str(e).encode())

    def do_POST(self):
        print(f"POST запрос: {self.path}")
        
        content_length = int(self.headers["Content-Length"])
        post_data = self.rfile.read(content_length)
        
        if self.path == "/register":
            data = json.loads(post_data)
            try:
                cur.execute("INSERT INTO users(username, password) VALUES(?,?)", 
                          (data["u"], data["p"]))
                db.commit()
                self.json({"status": "ok"})
            except sqlite3.IntegrityError:
                self.json({"status": "error", "message": "Пользователь уже существует"})
                
        elif self.path == "/login":
            data = json.loads(post_data)
            cur.execute("SELECT id, username, is_admin FROM users WHERE username=? AND password=?", 
                       (data["u"], data["p"]))
            u = cur.fetchone()
            if u:
                self.send_response(200)
                self.send_header("Set-Cookie", f"user={u[0]}")
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({
                    "id": u[0], 
                    "username": u[1],
                    "is_admin": u[2] if len(u) > 2 else 0
                }).encode())
            else:
                self.json({"error": "Invalid credentials"})
                
        elif self.path == "/buy":
            uid = self.user()
            if not uid:
                self.json({"error": "not logged in"})
                return
                
            data = json.loads(post_data)
            date = str(datetime.date.today())
            
            cur.execute("INSERT INTO orders(user_id, date) VALUES(?, ?)", (uid, date))
            oid = cur.lastrowid
            
            for item in data:
                cur.execute("INSERT INTO order_items(order_id, product_id, qty) VALUES(?, ?, ?)", 
                          (oid, item["id"], item.get("qty", 1)))
            
            db.commit()
            self.json({"ok": 1})
            
        elif self.path == "/logout":
            self.send_response(200)
            self.send_header("Set-Cookie", "user=; expires=Thu, 01 Jan 1970 00:00:00 GMT")
            self.end_headers()
            self.wfile.write(b"ok")

    def check_auth(self):
        uid = self.user()
        if uid:
            cur.execute("SELECT username, is_admin FROM users WHERE id=?", (uid,))
            user = cur.fetchone()
            if user:
                self.json({
                    "authenticated": True, 
                    "user": uid, 
                    "username": user[0],
                    "is_admin": user[1] if len(user) > 1 else 0
                })
                return
        self.json({"authenticated": False})

    def user(self):
        cookie = self.headers.get("Cookie")
        if cookie:
            cookies = {}
            for item in cookie.split(";"):
                item = item.strip()
                if "=" in item:
                    key, value = item.split("=", 1)
                    cookies[key.strip()] = value.strip()
            return cookies.get("user")
        return None

    def page(self, f):
        try:
            with open(f, "rb") as file:
                content = file.read()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(f"File {f} not found".encode())

    def file(self, f, t):
        try:
            with open(f, "rb") as file:
                content = file.read()
            self.send_response(200)
            self.send_header("Content-Type", t)
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()

    def json(self, d):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(d, ensure_ascii=False).encode())

if __name__ == "__main__":
    
    print("=" * 60)
    print("СЕРВЕР ЗАПУЩЕН НА http://localhost:8000")
    print("=" * 60)
    print("\n Доступные страницы:")
    print("http://localhost:8000/ - Главная")
    print("http://localhost:8000/login - Вход")
    print("http://localhost:8000/register - Регистрация")
    print("http://localhost:8000/profile - Профиль")
    print("http://localhost:8000/history - История")
    print("http://localhost:8000/cart - Корзина")
    print("http://localhost:8000/admin - Админ панель")

    server = HTTPServer(("localhost", 8000), Server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n Сервер остановлен")