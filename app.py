import os
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-this-secret')
db_url = os.getenv('DATABASE_URL', 'sqlite:///business.db')
if db_url.startswith('postgres://'):
    db_url = db_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

class Business(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, default='My Business')
    gstin = db.Column(db.String(20)); address = db.Column(db.Text); phone = db.Column(db.String(30)); email = db.Column(db.String(120))
    invoice_prefix = db.Column(db.String(20), default='INV'); state = db.Column(db.String(80), default='Delhi')

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False); sku = db.Column(db.String(80), unique=True); hsn = db.Column(db.String(20)); unit = db.Column(db.String(20), default='PCS')
    purchase_price = db.Column(db.Numeric(12,2), default=0); sale_price = db.Column(db.Numeric(12,2), default=0); gst_rate = db.Column(db.Numeric(5,2), default=0)
    stock = db.Column(db.Numeric(12,2), default=0); active = db.Column(db.Boolean, default=True)

class Party(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False); phone = db.Column(db.String(30)); gstin = db.Column(db.String(20)); address = db.Column(db.Text)
    kind = db.Column(db.String(20), default='customer')

class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True); invoice_no = db.Column(db.String(80), unique=True, nullable=False)
    party_id = db.Column(db.Integer, db.ForeignKey('party.id')); date = db.Column(db.Date, default=date.today); payment_status = db.Column(db.String(20), default='Cash')
    party = db.relationship('Party'); items = db.relationship('SaleItem', cascade='all, delete-orphan', back_populates='sale')

class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True); sale_id = db.Column(db.Integer, db.ForeignKey('sale.id'), nullable=False); product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    qty = db.Column(db.Numeric(12,2), nullable=False); rate = db.Column(db.Numeric(12,2), nullable=False); gst_rate = db.Column(db.Numeric(5,2), default=0); discount = db.Column(db.Numeric(12,2), default=0)
    sale = db.relationship('Sale', back_populates='items'); product = db.relationship('Product')

class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True); invoice_no = db.Column(db.String(80)); party_id = db.Column(db.Integer, db.ForeignKey('party.id')); date = db.Column(db.Date, default=date.today); payment_status = db.Column(db.String(20), default='Credit')
    party = db.relationship('Party'); items = db.relationship('PurchaseItem', cascade='all, delete-orphan', back_populates='purchase')

class PurchaseItem(db.Model):
    id = db.Column(db.Integer, primary_key=True); purchase_id = db.Column(db.Integer, db.ForeignKey('purchase.id'), nullable=False); product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    qty = db.Column(db.Numeric(12,2), nullable=False); rate = db.Column(db.Numeric(12,2), nullable=False); gst_rate = db.Column(db.Numeric(5,2), default=0); discount = db.Column(db.Numeric(12,2), default=0)
    purchase = db.relationship('Purchase', back_populates='items'); product = db.relationship('Product')

class BankEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True); date = db.Column(db.Date, default=date.today); entry_type = db.Column(db.String(20), nullable=False)
    category = db.Column(db.String(80), default='Other'); party = db.Column(db.String(150)); description = db.Column(db.Text); amount = db.Column(db.Numeric(12,2), nullable=False); mode = db.Column(db.String(30), default='Bank')

class StockMovement(db.Model):
    id = db.Column(db.Integer, primary_key=True); date = db.Column(db.Date, default=date.today); product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    movement_type = db.Column(db.String(20), nullable=False); qty = db.Column(db.Numeric(12,2), nullable=False); ref = db.Column(db.String(80)); note = db.Column(db.Text)
    product = db.relationship('Product')

with app.app_context():
    db.create_all()
    if not User.query.first(): db.session.add(User(username='admin', password_hash=generate_password_hash('admin123')))
    if not Business.query.first(): db.session.add(Business(name='My Business', invoice_prefix='INV'))
    db.session.commit()

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session: return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

def D(x): return Decimal(str(x or 0))
def money(x): return D(x).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
def line_total(qty, rate, gst, discount=0):
    taxable = max(D(qty) * D(rate) - D(discount), Decimal('0'))
    tax = taxable * D(gst) / Decimal('100')
    return money(taxable), money(tax), money(taxable + tax)
def doc_total(doc):
    rows = doc.items
    taxable = sum((line_total(i.qty,i.rate,i.gst_rate,i.discount)[0] for i in rows), Decimal('0'))
    tax = sum((line_total(i.qty,i.rate,i.gst_rate,i.discount)[1] for i in rows), Decimal('0'))
    return money(taxable), money(tax), money(taxable+tax)
app.jinja_env.globals.update(line_total=line_total, doc_total=doc_total, money=money)

@app.context_processor
def inject(): return {'business': Business.query.first(), 'today': date.today().isoformat()}

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        u=User.query.filter_by(username=request.form.get('username')).first()
        if u and check_password_hash(u.password_hash, request.form.get('password','')): session['user_id']=u.id; return redirect(url_for('dashboard'))
        flash('Invalid username or password','danger')
    return render_template('login.html')
@app.get('/logout')
def logout(): session.clear(); return redirect(url_for('login'))

@app.get('/')
@login_required
def dashboard():
    sales=Sale.query.all(); purchases=Purchase.query.all(); bank=BankEntry.query.all(); products=Product.query.filter_by(active=True).all()
    sales_total=sum((doc_total(x)[2] for x in sales),Decimal('0')); purchase_total=sum((doc_total(x)[2] for x in purchases),Decimal('0'))
    receipts=sum((D(x.amount) for x in bank if x.entry_type=='receipt'),Decimal('0')); payments=sum((D(x.amount) for x in bank if x.entry_type=='payment'),Decimal('0'))
    return render_template('dashboard.html', products=products, sales_total=sales_total, purchase_total=purchase_total, receipts=receipts, payments=payments, low_stock=[p for p in products if D(p.stock)<=5], recent_sales=Sale.query.order_by(Sale.date.desc(),Sale.id.desc()).limit(8).all())

@app.route('/products', methods=['GET','POST'])
@login_required
def products():
    if request.method=='POST':
        sku=request.form.get('sku') or None
        if sku and Product.query.filter_by(sku=sku).first(): flash('SKU already exists','danger'); return redirect(url_for('products'))
        db.session.add(Product(name=request.form['name'],sku=sku,hsn=request.form.get('hsn'),unit=request.form.get('unit','PCS'),purchase_price=money(request.form.get('purchase_price')),sale_price=money(request.form.get('sale_price')),gst_rate=D(request.form.get('gst_rate')),stock=D(request.form.get('stock'))))
        db.session.commit(); flash('Product added','success'); return redirect(url_for('products'))
    return render_template('products.html', products=Product.query.filter_by(active=True).order_by(Product.id.desc()).all())

@app.route('/products/<int:id>/edit', methods=['GET','POST'])
@login_required
def product_edit(id):
    p=Product.query.get_or_404(id)
    if request.method == 'POST':
        sku=request.form.get('sku') or None
        duplicate=Product.query.filter(Product.sku==sku, Product.id!=p.id).first() if sku else None
        if duplicate:
            flash('SKU already exists for another product','danger')
            return redirect(url_for('product_edit', id=p.id))
        p.name=request.form['name']
        p.sku=sku
        p.hsn=request.form.get('hsn')
        p.unit=request.form.get('unit','PCS')
        p.purchase_price=money(request.form.get('purchase_price'))
        p.sale_price=money(request.form.get('sale_price'))
        p.gst_rate=D(request.form.get('gst_rate'))
        db.session.commit()
        flash('Product updated','success')
        return redirect(url_for('products'))
    return render_template('product_edit.html', p=p)

@app.post('/products/<int:id>/delete')
@login_required
def product_delete(id):
    p=Product.query.get_or_404(id)
    used_in_sales=SaleItem.query.filter_by(product_id=p.id).first() is not None
    used_in_purchases=PurchaseItem.query.filter_by(product_id=p.id).first() is not None
    has_movements=StockMovement.query.filter_by(product_id=p.id).first() is not None
    if used_in_sales or used_in_purchases or has_movements:
        # Keep historical accounting data intact; hide the product from active stock lists.
        p.active=False
        db.session.commit()
        flash('Product has existing transactions, so it was archived instead of permanently deleted.','warning')
    else:
        db.session.delete(p)
        db.session.commit()
        flash('Product deleted','success')
    return redirect(url_for('products'))

@app.post('/products/<int:id>/adjust')
@login_required
def stock_adjust(id):
    p=Product.query.get_or_404(id); qty=D(request.form.get('qty')); direction=request.form.get('direction')
    if direction=='out' and D(p.stock)<qty: flash('Stock cannot go below zero','danger'); return redirect(url_for('products'))
    p.stock=D(p.stock)+(qty if direction=='in' else -qty); db.session.add(StockMovement(product_id=p.id,movement_type='adjustment',qty=(qty if direction=='in' else -qty),ref='ADJ',note=request.form.get('note'))); db.session.commit(); flash('Stock adjusted','success'); return redirect(url_for('products'))

@app.route('/parties', methods=['GET','POST'])
@login_required
def parties():
    if request.method=='POST': db.session.add(Party(name=request.form['name'],phone=request.form.get('phone'),gstin=request.form.get('gstin'),address=request.form.get('address'),kind=request.form.get('kind','customer'))); db.session.commit(); flash('Party saved','success'); return redirect(url_for('parties'))
    return render_template('parties.html', parties=Party.query.order_by(Party.name).all())

@app.route('/sale', methods=['GET','POST'])
@login_required
def sale():
    if request.method=='POST':
        product_ids=request.form.getlist('product_id[]'); qtys=request.form.getlist('qty[]'); rates=request.form.getlist('rate[]'); gsts=request.form.getlist('gst_rate[]'); discounts=request.form.getlist('discount[]')
        if not product_ids: flash('Add at least one item','danger'); return redirect(url_for('sale'))
        products=[]
        for pid,qty in zip(product_ids,qtys):
            p=Product.query.get_or_404(int(pid)); q=D(qty)
            if q<=0 or D(p.stock)<q: flash(f'Insufficient stock: {p.name}','danger'); return redirect(url_for('sale'))
            products.append((p,q))
        prefix=Business.query.first().invoice_prefix or 'INV'; inv=f'{prefix}-{Sale.query.count()+1:05d}'
        s=Sale(invoice_no=inv,party_id=request.form.get('party_id') or None,date=datetime.strptime(request.form['date'],'%Y-%m-%d').date(),payment_status=request.form.get('payment_status','Cash'))
        db.session.add(s); db.session.flush()
        for idx,(p,q) in enumerate(products):
            r=D(rates[idx]); g=D(gsts[idx]); dis=D(discounts[idx] if idx<len(discounts) else 0); s.items.append(SaleItem(product_id=p.id,qty=q,rate=r,gst_rate=g,discount=dis)); p.stock=D(p.stock)-q; db.session.add(StockMovement(product_id=p.id,movement_type='sale',qty=-q,ref=inv,note='Sales invoice'))
        db.session.commit(); flash(f'Sale {inv} recorded','success'); return redirect(url_for('invoice',sale_id=s.id))
    return render_template('sale.html', products=Product.query.filter_by(active=True).all(), parties=Party.query.filter_by(kind='customer').all(), entries=Sale.query.order_by(Sale.date.desc(),Sale.id.desc()).limit(100).all())

@app.route('/purchase', methods=['GET','POST'])
@login_required
def purchase():
    if request.method=='POST':
        product_ids=request.form.getlist('product_id[]'); qtys=request.form.getlist('qty[]'); rates=request.form.getlist('rate[]'); gsts=request.form.getlist('gst_rate[]'); discounts=request.form.getlist('discount[]')
        if not product_ids: flash('Add at least one item','danger'); return redirect(url_for('purchase'))
        pch=Purchase(invoice_no=request.form.get('invoice_no'),party_id=request.form.get('party_id') or None,date=datetime.strptime(request.form['date'],'%Y-%m-%d').date(),payment_status=request.form.get('payment_status','Credit'))
        db.session.add(pch); db.session.flush()
        for idx,pid in enumerate(product_ids):
            p=Product.query.get_or_404(int(pid)); q=D(qtys[idx]); r=D(rates[idx]); g=D(gsts[idx]); dis=D(discounts[idx] if idx<len(discounts) else 0)
            pch.items.append(PurchaseItem(product_id=p.id,qty=q,rate=r,gst_rate=g,discount=dis)); p.stock=D(p.stock)+q; db.session.add(StockMovement(product_id=p.id,movement_type='purchase',qty=q,ref=pch.invoice_no or f'PUR-{pch.id}',note='Purchase bill'))
        db.session.commit(); flash('Purchase recorded and stock increased','success'); return redirect(url_for('purchase'))
    return render_template('purchase.html', products=Product.query.filter_by(active=True).all(), parties=Party.query.filter_by(kind='supplier').all(), entries=Purchase.query.order_by(Purchase.date.desc(),Purchase.id.desc()).limit(100).all())

@app.route('/bank', methods=['GET','POST'])
@login_required
def bank():
    if request.method=='POST':
        amt=D(request.form['amount']);
        if amt<=0: flash('Amount must be greater than zero','danger'); return redirect(url_for('bank'))
        db.session.add(BankEntry(date=datetime.strptime(request.form['date'],'%Y-%m-%d').date(),entry_type=request.form['entry_type'],category=request.form['category'],party=request.form.get('party'),description=request.form.get('description'),amount=amt,mode=request.form.get('mode','Bank'))); db.session.commit(); flash('Bank/cash entry saved','success'); return redirect(url_for('bank'))
    entries=BankEntry.query.order_by(BankEntry.date.desc(),BankEntry.id.desc()).all(); balance=sum((D(e.amount) if e.entry_type=='receipt' else -D(e.amount) for e in entries),Decimal('0'))
    return render_template('bank.html',entries=entries,balance=balance)

@app.get('/invoice/<int:sale_id>')
@login_required
def invoice(sale_id): return render_template('invoice.html',s=Sale.query.get_or_404(sale_id))

@app.post('/sale/<int:id>/delete')
@login_required
def sale_delete(id):
    s=Sale.query.get_or_404(id)
    for i in s.items: i.product.stock=D(i.product.stock)+D(i.qty)
    db.session.delete(s); db.session.commit(); flash('Sale deleted and stock restored','success'); return redirect(url_for('sale'))

@app.post('/purchase/<int:id>/delete')
@login_required
def purchase_delete(id):
    pch=Purchase.query.get_or_404(id)
    for i in pch.items:
        if D(i.product.stock)<D(i.qty): flash('Cannot delete: stock is already lower than the purchased quantity.','danger'); return redirect(url_for('purchase'))
        i.product.stock=D(i.product.stock)-D(i.qty)
    db.session.delete(pch); db.session.commit(); flash('Purchase deleted and stock reversed','success'); return redirect(url_for('purchase'))

@app.get('/ledger')
@login_required
def ledger():
    parties=Party.query.order_by(Party.name).all(); selected=request.args.get('party_id',type=int); party=Party.query.get(selected) if selected else None
    rows=[]; balance=Decimal('0')
    if party:
        if party.kind=='customer':
            for s in Sale.query.filter_by(party_id=party.id).order_by(Sale.date,Sale.id):
                total=doc_total(s)[2]; rows.append((s.date,s.invoice_no,'Sale',total,s.payment_status)); balance+=total if s.payment_status!='Paid' else Decimal('0')
        else:
            for p in Purchase.query.filter_by(party_id=party.id).order_by(Purchase.date,purchase.id if False else Purchase.id):
                total=doc_total(p)[2]; rows.append((p.date,p.invoice_no or f'PUR-{p.id}','Purchase',total,p.payment_status)); balance+=total if p.payment_status!='Paid' else Decimal('0')
    return render_template('ledger.html',parties=parties,party=party,rows=rows,balance=money(balance))

@app.get('/reports')
@login_required
def reports():
    sales=Sale.query.all(); purchases=Purchase.query.all(); stock_value=sum((D(p.stock)*D(p.purchase_price) for p in Product.query.all()),Decimal('0'))
    sales_tax=sum((doc_total(s)[1] for s in sales),Decimal('0')); purchase_tax=sum((doc_total(p)[1] for p in purchases),Decimal('0'))
    return render_template('reports.html',sales=sales,purchases=purchases,stock_value=money(stock_value),sales_tax=money(sales_tax),purchase_tax=money(purchase_tax),products=Product.query.all())

@app.route('/settings',methods=['GET','POST'])
@login_required
def settings():
    b=Business.query.first()
    if request.method=='POST':
        b.name=request.form['name']; b.gstin=request.form.get('gstin'); b.address=request.form.get('address'); b.phone=request.form.get('phone'); b.email=request.form.get('email'); b.invoice_prefix=request.form.get('invoice_prefix','INV'); b.state=request.form.get('state','Delhi'); db.session.commit(); flash('Business settings updated','success'); return redirect(url_for('settings'))
    return render_template('settings.html',b=b)

@app.route('/change-password',methods=['GET','POST'])
@login_required
def change_password():
    if request.method=='POST':
        u=User.query.get(session['user_id'])
        if not check_password_hash(u.password_hash,request.form.get('old_password','')): flash('Old password is incorrect','danger')
        elif request.form.get('new_password') != request.form.get('confirm_password'): flash('Passwords do not match','danger')
        elif len(request.form.get('new_password',''))<6: flash('Use at least 6 characters','danger')
        else: u.password_hash=generate_password_hash(request.form['new_password']); db.session.commit(); flash('Password changed','success'); return redirect(url_for('dashboard'))
    return render_template('change_password.html')

if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT',5000)),debug=os.getenv('FLASK_DEBUG','0')=='1')
