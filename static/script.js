let cart = [];
let currentTaxRate = 6.25;

// Initialize
document.addEventListener('DOMContentLoaded', async () => {
    await renderProducts();
    updateTime();
    setInterval(updateTime, 1000);
    loadSettings();

    document.getElementById('save-settings').addEventListener('click', saveSettings);
    document.getElementById('checkout-btn').addEventListener('click', handleCheckout);
    document.getElementById('lookup-btn').addEventListener('click', handleLookup);
    
    const searchInput = document.getElementById('product-search');
    const clearBtn = document.getElementById('clear-search');
    
    searchInput.addEventListener('input', (e) => {
        const val = e.target.value;
        clearBtn.style.display = val ? 'block' : 'none';
        renderProducts(val);
    });
    
    clearBtn.addEventListener('click', () => {
        searchInput.value = '';
        clearBtn.style.display = 'none';
        renderProducts('');
        searchInput.focus();
    });
    
    // Modal close logic
    document.querySelector('.close-modal').addEventListener('click', () => {
        document.getElementById('receipt-modal').style.display = 'none';
    });
    window.addEventListener('click', (e) => {
        if (e.target.classList.contains('modal')) {
            e.target.style.display = 'none';
        }
    });
});

function updateTime() {
    const now = new Date();
    document.getElementById('current-time').textContent = now.toLocaleTimeString();
}

async function renderProducts(filter = "") {
    const grid = document.getElementById('products-grid');
    try {
        if (!window.allProducts) {
            const res = await fetch('/api/items');
            window.allProducts = await res.json();
        }
        
        const filtered = window.allProducts.filter(p => 
            p.name.toLowerCase().includes(filter.toLowerCase())
        );
        
        grid.innerHTML = filtered.map(p => `
            <div class="product-card" onclick="addToCart(${p.id})">
                <div class="product-icon">${p.icon}</div>
                <div class="product-name">${p.name}</div>
                <div class="product-price">$${p.price.toFixed(2)}</div>
                <div style="font-size: 0.7rem; color: var(--text-secondary); margin-top: 5px;">Stock: ${p.quantity_on_hand}</div>
            </div>
        `).join('');
    } catch (err) {
        grid.innerHTML = '<div style="color: #ef4444;">Error loading products</div>';
    }
}

function addToCart(productId) {
    const product = window.allProducts.find(p => p.id === productId);
    const existing = cart.find(item => item.id === productId);
    
    // Visual feedback on the card
    const cards = document.querySelectorAll('.product-card');
    const clickedCard = Array.from(cards).find(c => c.textContent.includes(product.name));
    if (clickedCard) {
        clickedCard.style.transform = 'scale(0.95)';
        setTimeout(() => clickedCard.style.transform = '', 100);
    }

    if (existing) {
        existing.quantity++;
    } else {
        cart.push({ ...product, quantity: 1 });
    }
    
    renderCart();
}

function removeFromCart(productId) {
    cart = cart.filter(item => item.id !== productId);
    renderCart();
}

function changeQuantity(productId, delta) {
    const item = cart.find(i => i.id === productId);
    if (item) {
        item.quantity += delta;
        if (item.quantity <= 0) {
            removeFromCart(productId);
        } else {
            renderCart();
        }
    }
}

function renderCart() {
    const container = document.getElementById('cart-items');
    if (cart.length === 0) {
        container.innerHTML = '<div style="text-align: center; color: var(--text-secondary); margin-top: 2rem;">Cart is empty</div>';
        updateTotals();
        return;
    }

    container.innerHTML = cart.map((item, index) => `
        <div class="cart-item" style="flex-direction: column; align-items: stretch; gap: 0.5rem;">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div class="cart-item-info">
                    <div class="cart-item-name">${item.name} ${!item.is_taxable ? '<span style="font-size: 0.7rem; opacity: 0.6;">(Tax Exempt)</span>' : ''}</div>
                    <div class="cart-item-qty">${item.quantity}x @ $${item.price.toFixed(2)}</div>
                </div>
                <div style="display: flex; align-items: center; gap: 1rem;">
                    <div class="qty-controls">
                        <button class="qty-btn" onclick="changeQuantity(${item.id}, -1)">-</button>
                        <span class="qty-val">${item.quantity}</span>
                        <button class="qty-btn" onclick="changeQuantity(${item.id}, 1)">+</button>
                    </div>
                    <div class="cart-item-price">$${(item.price * item.quantity).toFixed(2)}</div>
                    <button onclick="removeFromCart(${item.id})" style="background: none; border: none; color: #ef4444; cursor: pointer;">✕</button>
                </div>
            </div>
            <input type="text" placeholder="Add note (e.g. Extra Hot)" 
                   value="${item.note || ''}" 
                   oninput="updateItemNote(${index}, this.value)"
                   style="font-size: 0.75rem; padding: 0.25rem; background: rgba(255,255,255,0.05); border-style: dashed;">
        </div>
    `).join('');

    updateTotals();
}

function updateItemNote(index, value) {
    cart[index].note = value;
}

function updateTotals() {
    const subtotal = cart.reduce((sum, item) => sum + (item.price * item.quantity), 0);
    const taxableSubtotal = cart.filter(i => i.is_taxable).reduce((sum, item) => sum + (item.price * item.quantity), 0);
    
    const tax = taxableSubtotal * (currentTaxRate / 100);
    const total = subtotal + tax;

    document.getElementById('subtotal').textContent = `$${subtotal.toFixed(2)}`;
    document.getElementById('tax').textContent = `$${tax.toFixed(2)}`;
    document.getElementById('total').textContent = `$${total.toFixed(2)}`;
    document.getElementById('tax-percent-display').textContent = currentTaxRate.toFixed(2);
}

async function loadSettings() {
    try {
        const res = await fetch('/api/settings');
        const data = await res.json();
        
        currentTaxRate = data.tax_rate || 6.25;
        document.getElementById('tax-rate').value = currentTaxRate;
        
        document.getElementById('store-name').value = data.store_info.name;
        document.getElementById('store-tagline').value = data.store_info.tagline;
        document.getElementById('store-address').value = data.store_info.address;
        document.getElementById('store-website').value = data.store_info.website;
        document.getElementById('store-footer').value = data.store_info.footer;
        
        updateTotals();
    } catch (err) {
        console.error("Failed to load settings", err);
    }
}

async function saveSettings() {
    const btn = document.getElementById('save-settings');
    btn.textContent = "Saving...";
    
    currentTaxRate = parseFloat(document.getElementById('tax-rate').value) || 0;
    
    const settings = {
        printer_ip: "", // Obsolete
        tax_rate: currentTaxRate,
        store_info: {
            name: document.getElementById('store-name').value,
            tagline: document.getElementById('store-tagline').value,
            address: document.getElementById('store-address').value,
            website: document.getElementById('store-website').value,
            footer: document.getElementById('store-footer').value
        }
    };

    try {
        await fetch('/api/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings)
        });
        btn.textContent = "Saved!";
        updateTotals();
        setTimeout(() => btn.textContent = "Save Configuration", 2000);
    } catch (err) {
        btn.textContent = "Error!";
        console.error(err);
    }
}

async function handleCheckout() {
    if (cart.length === 0) {
        alert("Cart is empty!");
        return;
    }

    const btn = document.getElementById('checkout-btn');
    const originalText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = "Printing...";

    const subtotal = cart.reduce((sum, item) => sum + (item.price * item.quantity), 0);
    const taxableSubtotal = cart.filter(i => i.is_taxable).reduce((sum, item) => sum + (item.price * item.quantity), 0);
    const tax = taxableSubtotal * (currentTaxRate / 100);

    const transaction = {
        items: cart.map(item => ({
            name: item.name,
            price: item.price,
            quantity: item.quantity,
            note: item.note || null,
            is_taxable: item.is_taxable
        })),
        subtotal: subtotal,
        tax: tax,
        tax_rate: currentTaxRate,
        total: subtotal + tax,
        customer_name: document.getElementById('customer-name').value.trim() || null
    };

    try {
        const res = await fetch('/api/print', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(transaction)
        });
        
        const data = await res.json();
        
        if (res.ok) {
            cart = [];
            document.getElementById('customer-name').value = '';
            renderCart();
            // Invalidate product cache so stock counts refresh
            window.allProducts = null;
            const currentFilter = document.getElementById('product-search').value || '';
            renderProducts(currentFilter);
            
            if (data.print_status === false) {
                btn.innerHTML = `Saved! [${data.order_id}] (Printer Offline)`;
                btn.style.background = "#f59e0b"; // Warning color
            } else {
                btn.innerHTML = `Success! [${data.order_id}]`;
            }

            setTimeout(() => {
                btn.disabled = false;
                btn.innerHTML = originalText;
                btn.style.background = "";
            }, 4000);
            
            // Auto-show digital receipt even if print failed
            showDigitalReceipt(data.transaction_id);
        } else {
            throw new Error(data.detail || "Server error");
        }
    } catch (err) {
        alert("Error: " + err.message);
        btn.disabled = false;
        btn.innerHTML = originalText;
    }
}

async function handleLookup() {
    const id = document.getElementById('lookup-id').value.trim();
    if (!id) return;

    const btn = document.getElementById('lookup-btn');
    btn.textContent = "Searching...";

    try {
        const res = await fetch(`/api/transactions/${id}`);
        if (!res.ok) throw new Error("Transaction not found");
        
        const data = await res.json();
        btn.textContent = "Found!";
        setTimeout(() => btn.textContent = "Find Transaction", 2000);
        
        showDigitalReceipt(id, data);
    } catch (err) {
        btn.textContent = "Not Found";
        setTimeout(() => btn.textContent = "Find Transaction", 2000);
    }
}

async function showDigitalReceipt(trxId, data = null) {
    if (!data) {
        const res = await fetch(`/api/transactions/${trxId}`);
        data = await res.json();
    }

    const settingsRes = await fetch('/api/settings');
    const settings = await settingsRes.json();

    const container = document.getElementById('digital-receipt');
    
    container.innerHTML = `
        <div style="text-align: center; margin-bottom: 1rem; position: relative;">
            <img src="data:image/png;base64,${data.receipt_image}" style="max-width: 100%; border-radius: 4px; box-shadow: 0 4px 15px rgba(0,0,0,0.1); filter: contrast(1.1) brightness(0.95);" alt="Digital Receipt">
            <div style="position: absolute; top: 0; left: 0; right: 0; bottom: 0; pointer-events: none; background: linear-gradient(to bottom, rgba(255,255,255,0.05) 0%, rgba(255,255,255,0) 100%);"></div>
        </div>
    `;

    document.getElementById('receipt-modal').style.display = 'flex';
    
    const downloadBtn = document.getElementById('download-receipt-btn');
    if (downloadBtn) {
        downloadBtn.onclick = () => {
            window.location.href = `/api/download/${data.transaction_uuid}`;
        };
    }
    
    const reprintBtn = document.getElementById('reprint-btn');
    if (reprintBtn) {
        reprintBtn.onclick = async () => {
            const originalText = reprintBtn.innerText;
            reprintBtn.innerText = 'Printing...';
            reprintBtn.disabled = true;
            
            try {
                const res = await fetch(`/api/reprint/${data.transaction_uuid}`, { method: 'POST' });
                const result = await res.json();
                if (result.print_status) {
                    alert('Reprint sent to printer successfully!');
                } else {
                    alert('Failed to reprint: ' + result.message);
                }
            } catch (e) {
                alert('Network error while reprinting.');
            } finally {
                reprintBtn.innerText = originalText;
                reprintBtn.disabled = false;
            }
        };
    }
}
