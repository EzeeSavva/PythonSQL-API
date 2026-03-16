import threading
import time
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pyodbc

# --- CONFIGURACION ---
app = FastAPI()

# Configuración CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Datos de conexión
CONN_STR = (
    "Driver={SQL Server};"
    "Server=.;"  # Punto es localhost
    "Database=ProyectoAPI;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

# --- ARQUITECTURA TIPO C (GLOBAL + SEMAFORO) ---
global_conn = None
db_lock = threading.Lock() # CRITICAL_SECTION

@app.on_event("startup")
def startup_event():
    global global_conn
    print(">>> INICIANDO SERVIDOR PYTHON...")
    print("1. Conectando a SQL Server (Espere)...")
    try:
        global_conn = pyodbc.connect(CONN_STR)
        print(">>> CONEXION ESTABLECIDA Y LISTA <<<")
        print(">>> SERVIDOR ULTRA-RAPIDO (GLOBAL CONNECTION) <<<")
    except Exception as e:
        print(f"!!! ERROR FATAL: {e}")

# Modelo de datos
class ProductoModelo(BaseModel):
    nombre: str
    precio: float
    stock: int

# --- FUNCION DE VALIDACION (Usando la conexión global) ---
def verificar_key(key: str):
    # Usamos el semáforo (Lock) igual que EnterCriticalSection
    with db_lock:
        cursor = global_conn.cursor()
        cursor.execute("SELECT count(*) FROM Clientes WHERE api_key = ? AND activo = 1", key)
        existe = cursor.fetchone()[0]
        # No cerramos nada, la conexión sigue viva
    
    if not existe:
        print(f"[RECHAZADO] Key invalida: {key}")
        raise HTTPException(status_code=403, detail="Key invalida")

# --- RUTAS ---

@app.get("/")
def leer_productos(key: str = Query(...)):
    # Log visual
    print(f"[{threading.get_ident()}] GET Solicitado -> Enviando JSON...")
    
    verificar_key(key)
    
    with db_lock: # Semaforo Rojo
        cursor = global_conn.cursor()
        cursor.execute("SELECT id, nombre, precio, stock FROM Productos")
        filas = cursor.fetchall()
        # Semáforo Verde (automático al salir del with)

    productos = []
    for row in filas:
        productos.append({
            "id": row.id,
            "item": row.nombre,
            "valor": row.precio,
            "cantidad": row.stock
        })
    return productos

@app.post("/")
def crear_producto(producto: ProductoModelo, key: str = Query(...)):
    print(f"[{threading.get_ident()}] POST Recibido -> Guardando {producto.nombre}...")
    
    verificar_key(key)
    
    with db_lock:
        cursor = global_conn.cursor()
        sql = "INSERT INTO Productos (nombre, precio, stock) VALUES (?, ?, ?)"
        cursor.execute(sql, (producto.nombre, producto.precio, producto.stock))
        global_conn.commit() # Guardamos cambios
        print("   >>> Producto Guardado OK")

    return {"mensaje": "Guardado exitosamente"}

@app.delete("/")
def borrar_producto(id: int, key: str = Query(...)):
    print(f"[{threading.get_ident()}] DELETE Solicitado para ID {id}...")
    
    verificar_key(key)
    
    with db_lock:
        cursor = global_conn.cursor()
        cursor.execute("DELETE FROM Productos WHERE id = ?", id)
        global_conn.commit()
        print(f"   >>> Producto ID {id} Eliminado")
    
    return {"mensaje": "Borrado"}

@app.post("/vender")
def vender_producto(id: int, key: str = Query(...)):
    print(f"[{threading.get_ident()}] VENTA solicitada para ID {id}...")
    
    verificar_key(key)
    
    with db_lock:
        cursor = global_conn.cursor()
        sql = "UPDATE Productos SET stock = stock - 1 WHERE id = ? AND stock > 0"
        cursor.execute(sql, id)
        filas_afectadas = cursor.rowcount
        global_conn.commit()

    if filas_afectadas == 0:
        print("   >>> ERROR: Sin stock o producto inexistente.")
        raise HTTPException(status_code=409, detail="Sin stock")
    
    print("   >>> Venta registrada! Stock descontado.")
    return {"mensaje": "Vendido"}