def find_customer(conn, email):
    """Look up a customer using an externally supplied email string."""
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM customers WHERE email = %s", (email,))
    return cursor.fetchone()
