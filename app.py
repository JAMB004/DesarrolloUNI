from flask import Flask, render_template, request, redirect, session, send_file
from db import get_connection
import hashlib
import psycopg2.extras
import psycopg2
from reportlab.platypus import SimpleDocTemplate, Table
from reportlab.lib.pagesizes import letter
import openpyxl

app = Flask(__name__)
app.secret_key = "clave_secreta"

# Ruta de inicio
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form["usuario"]
        password = request.form["password"]

        pass_hash = hashlib.md5(password.encode()).hexdigest()

        conn = get_connection()
        cur = conn.cursor()
        cur.execute(
            "SELECT usuario FROM cuentas WHERE usuario=%s AND pass=%s",
            (usuario, pass_hash)
        )
        user = cur.fetchone()
        conn.close()

        if user:
            session["usuario"] = user[0]
            return redirect("/dashboard")
        else:
            return render_template("login.html", error="Usuario o contraseña incorrectos")

    return render_template("login.html")

# Ruta de registro
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        usuario = request.form["usuario"]
        password = request.form["password"]

        pass_hash = hashlib.md5(password.encode()).hexdigest()

        conn = get_connection()
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) FROM cuentas WHERE usuario=%s", (usuario,))
        existe = cur.fetchone()[0]

        if existe > 0:
            conn.close()
            return render_template("register.html", error="El usuario ya existe")

        cur.execute(
            "INSERT INTO cuentas (usuario, pass) VALUES (%s, %s)",
            (usuario, pass_hash)
        )
        conn.commit()
        conn.close()

        return redirect("/")

    return render_template("register.html")

# Ruta para el menú (dashboard con sidebar)
# DASHBOARD
@app.route("/dashboard")
def dashboard():
    if "usuario" not in session:
        return redirect("/")
    return redirect("/proveedores")

# PROVEEDORES
@app.route("/proveedores", methods=["GET", "POST"])
def proveedores():
    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    if request.method == "POST":
        cur.execute(
            "INSERT INTO proveedores (nombre, telefono) VALUES (%s, %s)",
            (request.form["nombre"], request.form["telefono"])
        )
        conn.commit()

    cur.execute(
        "SELECT id_proveedor, nombre, telefono FROM proveedores ORDER BY id_proveedor"
    )
    proveedores = cur.fetchall()

    conn.close()
    return render_template("proveedores.html", proveedores=proveedores)

@app.route("/proveedor/editar/<int:id>", methods=["POST"])
def editar_proveedor(id):
    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE proveedores
        SET nombre=%s, telefono=%s
        WHERE id_proveedor=%s
    """, (
        request.form["nombre"],
        request.form["telefono"],
        id
    ))

    conn.commit()
    conn.close()
    return redirect("/proveedores")

# PRODUCTOS
@app.route("/productos", methods=["GET", "POST"])
def productos():
    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    # AGREGAR PRODUCTO
    if request.method == "POST":
        cur.execute("""
            INSERT INTO productos
            (nombre, descripcion, precio_compra, precio_venta, id_proveedor)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            request.form["nombre"],
            request.form["descripcion"],
            request.form["precio_compra"],
            request.form["precio_venta"],
            request.form["id_proveedor"]
        ))
        conn.commit()

    # PROVEEDORES (para el select)
    cur.execute("SELECT id_proveedor, nombre FROM proveedores")
    proveedores = cur.fetchall()

    # LISTAR PRODUCTOS
    cur.execute("""
        SELECT p.id_producto,
               p.nombre,
               p.descripcion,
               p.precio_compra,
               p.precio_venta,
               pr.nombre
        FROM productos p
        JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
        ORDER BY p.id_producto
    """)
    productos = cur.fetchall()

    conn.close()
    return render_template(
        "productos.html",
        productos=productos,
        proveedores=proveedores
    )

@app.route("/producto/editar/<int:id>", methods=["POST"])
def editar_producto(id):
    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE productos SET
        nombre=%s,
        descripcion=%s,
        precio_compra=%s,
        precio_venta=%s,
        id_proveedor=%s
        WHERE id_producto=%s
    """, (
        request.form["nombre"],
        request.form["descripcion"],
        request.form["precio_compra"],
        request.form["precio_venta"],
        request.form["id_proveedor"],
        id
    ))

    conn.commit()
    conn.close()
    return redirect("/productos")

@app.route("/compras", methods=["GET","POST"])
def compras():

    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    # -------------------------
    # SI ES POST, GUARDA COMPRA
    # -------------------------
    if request.method == "POST":
        id_proveedor = request.form["proveedor"]
        id_producto = request.form["producto"]
        cantidad = int(request.form["cantidad"])
        precio = float(request.form["precio_unitario"])
        subtotal = cantidad * precio

        # insertar compra
        cur.execute(
            "INSERT INTO compras (id_proveedor, total) VALUES (%s, %s) RETURNING id_compra",
            (id_proveedor, subtotal)
        )
        id_compra = cur.fetchone()[0]

        # detalle compra
        cur.execute("""
            INSERT INTO detalle_compras (id_compra, id_producto, cantidad, precio_unitario)
            VALUES (%s, %s, %s, %s)
        """, (id_compra, id_producto, cantidad, precio))

        # inventario
        cur.execute(
            "SELECT stock FROM inventario WHERE id_producto=%s",
            (id_producto,)
        )
        invent = cur.fetchone()

        if invent:
            cur.execute(
                "UPDATE inventario SET stock = stock + %s WHERE id_producto=%s",
                (cantidad, id_producto)
            )
        else:
            cur.execute(
                "INSERT INTO inventario (id_producto, stock) VALUES (%s, %s)",
                (id_producto, cantidad)
            )

        conn.commit()

    # ------------------------------------------
    # ESTO SE EJECUTA EN GET Y TAMBIÉN DESPUÉS DEL POST
    # ------------------------------------------

    # proveedores
    cur.execute("SELECT id_proveedor, nombre FROM proveedores")
    proveedores = cur.fetchall()

    # historial compras
    cur.execute("""
        SELECT c.id_compra, p.nombre, c.fecha_compra, c.total
        FROM compras c
        JOIN proveedores p ON c.id_proveedor = p.id_proveedor
        ORDER BY c.fecha_compra DESC
    """)
    historial = cur.fetchall()

    conn.close()

    return render_template("compras.html",
        proveedores=proveedores,
        historial=historial
    )



@app.route("/productos_por_proveedor/<int:id>")
def productos_por_proveedor(id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT id_producto, nombre, precio_compra
        FROM productos
        WHERE id_proveedor = %s
    """, (id,))

    productos = cur.fetchall()
    conn.close()

    return {"productos": productos}

@app.route("/inventario")
def inventario():

    if "usuario" not in session:
        return redirect("/")

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT i.id_inventario, p.nombre, i.stock
        FROM inventario i
        JOIN productos p ON i.id_producto = p.id_producto
        ORDER BY p.nombre;
    """)

    inventario = cur.fetchall()

    conn.close()

    return render_template("inventario.html", inventario=inventario)


@app.route("/ventas", methods=["GET"])
def ventas():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM clientes ORDER BY nombre")
    clientes = cur.fetchall()

    cur.close()
    conn.close()

    return render_template("ventas.html", clientes=clientes)

@app.route("/ventas/buscar", methods=["POST"])
def ventas_buscar():

    if "usuario" not in session:
        return redirect("/")

    ci = request.form["ci"]

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id_cliente, nombre, telefono FROM clientes WHERE ci = %s", (ci,))
    cliente = cur.fetchone()

    cur.close()
    conn.close()

    # cliente existe → facturar
    if cliente:
        id_cliente = cliente[0]  # ahora sí, porque cliente no es None
        return redirect(f"/ventas/facturar/{id_cliente}")

    # si no existe → mostrar formulario para registrarlo
    return render_template("ventas.html", nuevo=True, ci=ci)

@app.route("/ventas/nuevo", methods=["POST"])
def ventas_nuevo():

    if "usuario" not in session:
        return redirect("/")

    ci = request.form["ci"]
    nombre = request.form["nombre"]
    telefono = request.form["telefono"]

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO clientes (ci, nombre, telefono)
        VALUES (%s, %s, %s)
    """, (ci, nombre, telefono))

    conn.commit()

    id_cliente = cur.lastrowid   # obtener el id autogenerado correctamente

    cur.close()
    conn.close()

    return redirect(f"/ventas/facturar/{id_cliente}")



@app.route("/ventas/facturar/<int:id_cliente>")
def facturar(id_cliente):

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("SELECT * FROM clientes WHERE id_cliente=%s", (id_cliente,))
    cliente = cur.fetchone()

    cur.execute("""
        SELECT p.id_producto, p.nombre, p.precio_venta, i.stock
        FROM productos p
        INNER JOIN inventario i ON p.id_producto = i.id_producto
        ORDER BY p.nombre
    """)
    productos = cur.fetchall()

    # iniciar factura vacía
    factura = session.get("factura", [])


    cur.close()
    conn.close()

    return render_template(
        "facturacion.html", 
        cliente=cliente,
        productos=productos,
        factura=factura
    )




@app.route("/factura/agregar", methods=["POST"])
def factura_agregar():
    id_cliente = request.form["id_cliente"]   # <<<<<< recuperar cliente
    prod_id = request.form["producto"]
    cant = int(request.form["cantidad"])

    conn = get_connection()

    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute("""
        SELECT p.id_producto,p.nombre,p.precio_venta,i.stock
        FROM productos p
        INNER JOIN inventario i ON p.id_producto=i.id_producto
        WHERE p.id_producto=%s
    """, (prod_id,))

    producto = cur.fetchone()

    if producto["stock"] < cant:
        flash(f"No hay stock suficiente. Disponible: {producto['stock']}")
        return redirect(f"/ventas/facturar/{id_cliente}")

    subtotal = producto["precio_venta"] * cant

    factura = session.get("factura", [])
    factura.append({
        "id_producto": producto["id_producto"],
        "nombre": producto["nombre"],
        "cantidad": cant,
        "precio": producto["precio_venta"],
        "subtotal": subtotal
    })
    session["factura"] = factura

    cur.close()
    conn.close()

    return redirect(f"/ventas/facturar/{id_cliente}")


@app.route("/factura/eliminar/<int:index>")
def factura_eliminar(index):
    factura = session.get("factura", [])
    if index < len(factura):
        factura.pop(index)
    session["factura"] = factura
    return redirect(request.referrer)

@app.route("/factura/finalizar/<int:id_cliente>", methods=["POST"])
def factura_finalizar(id_cliente):
    factura = session.get("factura", [])

    if not factura:
        flash("No hay productos en la factura")
        return redirect("/ventas")

    conn = get_connection()
    cur = conn.cursor()

    total = sum(float(item["subtotal"]) for item in factura)

    cur.execute("""
        INSERT INTO ventas(id_cliente,fecha_venta,total)
        VALUES(%s,NOW(),%s)
        RETURNING id_venta
    """, (id_cliente, total))

    id_venta = cur.fetchone()[0]

    for item in factura:
        cur.execute("""
            INSERT INTO detalle_ventas(id_venta,id_producto,cantidad,precio_unitario)
            VALUES(%s,%s,%s,%s)
        """, (
            id_venta,
            item["id_producto"],
            int(item["cantidad"]),
            float(item["precio"])
        ))

        cur.execute("""
            UPDATE inventario
            SET stock = stock - %s
            WHERE id_producto=%s
        """, (item["cantidad"], item["id_producto"]))

    conn.commit()
    cur.close()
    conn.close()

    session["factura"] = []

    return redirect(f"/comprobante/{id_venta}")


@app.route("/comprobante/<int:id_venta>")
def comprobante(id_venta):
    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


    cur.execute("""
        SELECT v.id_venta,v.fecha_venta,v.total,c.nombre,c.ci,c.telefono
        FROM ventas v
        INNER JOIN clientes c ON v.id_cliente=c.id_cliente
        WHERE id_venta=%s
    """, (id_venta,))
    venta = cur.fetchone()

    cur.execute("""
        SELECT d.cantidad,d.precio_unitario,p.nombre
        FROM detalle_ventas d
        INNER JOIN productos p ON d.id_producto=p.id_producto
        WHERE d.id_venta=%s
    """, (id_venta,))
    detalles = cur.fetchall()

    return render_template(
        "comprobante.html",
        venta=venta,
        detalles=detalles
    )

@app.route("/reportes", methods=["GET","POST"])
def reportes():

    if request.method == "POST":
        tipo = request.form["tipo"]
        return redirect(f"/reportes/{tipo}")

    return render_template("reportes.html")

@app.route("/reportes/<tipo>")
def reportes_preview(tipo):

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    query = ""

    if tipo == "proveedores":
        query = "SELECT nombre, telefono FROM proveedores"

    elif tipo == "clientes":
        query = """
            SELECT id_cliente, nombre, ci, telefono 
            FROM clientes
        """

    elif tipo == "compras":
        query = """
            SELECT
                TO_CHAR(c.fecha_compra, 'YYYY-MM-DD') AS fecha_compra,
                pr.nombre AS proveedor,
                p.nombre AS producto,
                dc.cantidad,
                dc.precio_unitario,
                c.total AS total_compra
            FROM compras c
            JOIN detalle_compras dc ON c.id_compra = dc.id_compra
            JOIN productos p ON dc.id_producto = p.id_producto
            LEFT JOIN proveedores pr ON c.id_proveedor = pr.id_proveedor
            ORDER BY c.fecha_compra DESC, c.id_compra
        """

    elif tipo == "productos":
        query = """
            SELECT
                pr.nombre AS proveedor,
                p.nombre AS producto,
                p.descripcion,
                p.precio_compra,
                p.precio_venta,
                i.stock
            FROM productos p
            LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
            LEFT JOIN inventario i ON p.id_producto = i.id_producto
            ORDER BY pr.nombre, p.nombre
        """

    elif tipo == "ventas":
        query = """
            SELECT
                v.id_venta,
                v.fecha_venta,
                c.nombre AS cliente,
                p.nombre AS producto,
                dv.cantidad,
                dv.precio_unitario,
                (dv.cantidad * dv.precio_unitario) AS subtotal,
                v.total AS total_venta
            FROM ventas v
            JOIN detalle_ventas dv ON v.id_venta = dv.id_venta
            JOIN productos p ON dv.id_producto = p.id_producto
            LEFT JOIN clientes c ON v.id_cliente = c.id_cliente
            ORDER BY v.fecha_venta DESC, v.id_venta
        """

    cur.execute(query)
    datos = cur.fetchall()

    cur.close()
    conn.close()

    return render_template("preview.html", datos=datos, tipo=tipo)

@app.route("/reportes/pdf/<tipo>")
def reportes_pdf(tipo):

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    
    # usa la misma funcion que antes
    cur.execute(get_query(tipo))
    datos = cur.fetchall()

    columnas = list(datos[0].keys())
    filas = [list(d.values()) for d in datos]

    archivo = f"reporte_{tipo}.pdf"
    doc = SimpleDocTemplate(archivo, pagesize=letter)

    tabla = Table([columnas] + filas)
    doc.build([tabla])

    return send_file(archivo, as_attachment=True)

@app.route("/reportes/excel/<tipo>")
def reportes_excel(tipo):

    conn = get_connection()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute(get_query(tipo))
    datos = cur.fetchall()

    columnas = list(datos[0].keys())
    filas = [list(d.values()) for d in datos]

    wb = openpyxl.Workbook()
    ws = wb.active

    ws.append(columnas)

    for f in filas:
        ws.append(f)

    archivo = f"reporte_{tipo}.xlsx"
    wb.save(archivo)

    return send_file(archivo, as_attachment=True)

def get_query(tipo):
    consultas = {
        "proveedores": """
            SELECT nombre, telefono 
            FROM proveedores
        """,

        "clientes": """
            SELECT id_cliente, nombre, ci, telefono 
            FROM clientes
        """,

        "compras": """
            SELECT
                TO_CHAR(c.fecha_compra, 'YYYY-MM-DD') AS fecha,
                pr.nombre AS proveedor,
                p.nombre AS producto,
                dc.cantidad AS cantidad,
                dc.precio_unitario AS precio_unitario,
                c.total AS total
            FROM compras c
            JOIN detalle_compras dc ON c.id_compra = dc.id_compra
            JOIN productos p ON dc.id_producto = p.id_producto
            LEFT JOIN proveedores pr ON c.id_proveedor = pr.id_proveedor
            ORDER BY c.fecha_compra DESC, c.id_compra
        """,

        "productos": """
            SELECT
                pr.nombre AS proveedor,
                p.nombre AS producto,
                p.descripcion AS descripcion,
                p.precio_compra AS precio_compra,
                p.precio_venta AS precio_venta,
               i.stock AS stock
            FROM productos p
            LEFT JOIN proveedores pr ON p.id_proveedor = pr.id_proveedor
            LEFT JOIN inventario i ON p.id_producto = i.id_producto
            ORDER BY pr.nombre, p.nombre
        """,

        "ventas": """
            SELECT
                v.id_venta AS id_venta,
                v.fecha_venta AS fecha,
                c.nombre AS cliente,
                p.nombre AS producto,
                dv.cantidad AS cantidad,
                dv.precio_unitario AS precio_unitario,
                dv.cantidad * dv.precio_unitario AS subtotal,
                v.total AS total
            FROM ventas v
            JOIN detalle_ventas dv ON v.id_venta = dv.id_venta
            JOIN productos p ON dv.id_producto = p.id_producto
            LEFT JOIN clientes c ON v.id_cliente = c.id_cliente
            ORDER BY v.fecha_venta DESC, v.id_venta
        """
    }

    return consultas.get(tipo)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")




if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
