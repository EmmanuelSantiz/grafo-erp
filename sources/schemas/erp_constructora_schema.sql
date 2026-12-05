-- Sanitized subset of ERP El Constructor (constructora/database/init.sql)
-- Used as reference schema for GrafoERP read-only ingestion.

CREATE TABLE suppliers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    rfc VARCHAR(20),
    name VARCHAR(150) NOT NULL,
    contact_name VARCHAR(120),
    email VARCHAR(150),
    phone VARCHAR(40),
    credit_days INT DEFAULT 30,
    active TINYINT(1) DEFAULT 1
);

CREATE TABLE categories (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    description TEXT
);

CREATE TABLE warehouses (
    id INT AUTO_INCREMENT PRIMARY KEY,
    code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    type VARCHAR(30) NOT NULL,
    location VARCHAR(150),
    is_default TINYINT(1) DEFAULT 0,
    active TINYINT(1) DEFAULT 1
);

CREATE TABLE products (
    id INT AUTO_INCREMENT PRIMARY KEY,
    sku VARCHAR(60) NOT NULL UNIQUE,
    codigo VARCHAR(60),
    name VARCHAR(180) NOT NULL,
    description TEXT,
    category_id INT,
    active TINYINT(1) DEFAULT 1
);

CREATE TABLE inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    warehouse_id INT NOT NULL,
    quantity DECIMAL(12,2) NOT NULL DEFAULT 0,
    min_stock DECIMAL(12,2) NOT NULL DEFAULT 0,
    reorder_point DECIMAL(12,2) NOT NULL DEFAULT 0,
    last_cost DECIMAL(12,2) DEFAULT 0,
    average_cost DECIMAL(12,2) DEFAULT 0
);

CREATE TABLE customers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    rfc VARCHAR(20),
    name VARCHAR(150) NOT NULL,
    email VARCHAR(150),
    phone VARCHAR(40),
    credit_limit DECIMAL(12,2) DEFAULT 0,
    credit_days INT DEFAULT 0,
    active TINYINT(1) DEFAULT 1
);

CREATE TABLE sales (
    id INT AUTO_INCREMENT PRIMARY KEY,
    folio VARCHAR(40) NOT NULL UNIQUE,
    customer_id INT NOT NULL,
    status VARCHAR(30) NOT NULL,
    payment_method VARCHAR(30),
    subtotal DECIMAL(12,2),
    tax DECIMAL(12,2),
    total DECIMAL(12,2),
    delivery_needed TINYINT(1) DEFAULT 0,
    created_at DATETIME
);

CREATE TABLE sale_lines (
    id INT AUTO_INCREMENT PRIMARY KEY,
    sale_id INT NOT NULL,
    product_id INT NOT NULL,
    warehouse_id INT NOT NULL,
    quantity DECIMAL(12,2) NOT NULL,
    unit_price DECIMAL(12,2) NOT NULL,
    total DECIMAL(12,2) NOT NULL
);

CREATE TABLE purchase_orders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    supplier_id INT NOT NULL,
    warehouse_id INT NOT NULL,
    status VARCHAR(30) NOT NULL,
    total_amount DECIMAL(12,2),
    created_at DATETIME
);

CREATE TABLE purchase_order_lines (
    id INT AUTO_INCREMENT PRIMARY KEY,
    purchase_order_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity DECIMAL(12,2) NOT NULL,
    unit_cost DECIMAL(12,2) NOT NULL,
    total DECIMAL(12,2) NOT NULL
);

CREATE TABLE accounts_receivable (
    id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    sale_id INT,
    amount DECIMAL(12,2) NOT NULL,
    balance DECIMAL(12,2) NOT NULL,
    due_date DATE,
    status VARCHAR(30) NOT NULL
);

CREATE TABLE deliveries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    sale_id INT,
    content_description VARCHAR(255),
    delivery_address VARCHAR(255),
    status VARCHAR(30) NOT NULL,
    scheduled_at DATETIME
);
