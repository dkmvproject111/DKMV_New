from django.shortcuts import render, redirect
from django.http import HttpResponse, JsonResponse
from carts.models import CartItem
from .forms import OrderForm
import datetime
from .models import Order, Payment, OrderProduct
import json
from store.models import Product
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from coupon.models import Coupon
from django.contrib.auth.decorators import login_required

def place_order(request, total=0, quantity=0):
    current_user = request.user

    # --- 1. TÍNH TOÁN TỔNG GIÁ VÀ XỬ LÝ COUPON ---
    discount_amount = 0
    grand_total = 0
    coupon_percent = int(request.session.get("coupon_percent", 0))
    coupon_id = request.session.get("coupon_id")
    coupon_code = None

    if coupon_id:
        try:
            coupon_obj = Coupon.objects.get(id=coupon_id)
            coupon_code = coupon_obj.code
        except Coupon.DoesNotExist:
            coupon_code = None

    cart_items = CartItem.objects.filter(user=current_user)
    cart_count = cart_items.count()
    if cart_count <= 0:
        return redirect('store')

    for cart_item in cart_items:
        total += (cart_item.product.price * cart_item.quantity)
        quantity += cart_item.quantity

    if coupon_percent > 0:
        discount_amount = round(total * (coupon_percent / 100), 2)

    sub_total_after_discount = total - discount_amount
    VAT = sub_total_after_discount * 0.08
    grand_total = sub_total_after_discount + VAT

    if request.method == 'POST':
        form = OrderForm(request.POST)
        if form.is_valid():
            # --- 2. LƯU THÔNG TIN ĐẶT HÀNG (Order) ---
            data = Order()
            data.user = current_user
            data.first_name = form.cleaned_data['first_name']
            data.last_name = form.cleaned_data['last_name']
            data.phone = form.cleaned_data['phone']
            data.email = form.cleaned_data['email']
            data.address_line_1 = form.cleaned_data['address_line_1']
            data.address_line_2 = form.cleaned_data['address_line_2']
            data.country = form.cleaned_data['country']
            data.state = form.cleaned_data['state']
            data.city = form.cleaned_data['city']
            data.order_note = form.cleaned_data['order_note']
            data.order_total = grand_total
            data.VAT = VAT
            data.coupon = coupon_code
            data.discount = discount_amount
            data.ip = request.META.get('REMOTE_ADDR')
            # is_ordered = False (mặc định) vì mới chỉ tạo đơn, chưa thanh toán
            data.save()

            # Tạo số thứ tự đơn hàng
            yr = int(datetime.date.today().strftime('%Y'))
            dt = int(datetime.date.today().strftime('%d'))
            mt = int(datetime.date.today().strftime('%m'))
            d = datetime.date(yr, mt, dt)
            current_date = d.strftime("%Y%m%d")
            order_number = current_date + str(data.id)
            data.order_number = order_number
            data.save()

            order = data  # Dùng đối tượng Order vừa lưu

            # --- 3. HIỂN THỊ TRANG payment.html (KHÔNG XỬ LÝ THANH TOÁN Ở ĐÂY) ---
            context = {
                'order': order,
                'cart_items': cart_items,
                'total': total,
                'discount_amount': discount_amount,
                'sub_total_after_discount': sub_total_after_discount,
                'VAT': VAT,
                'grand_total': grand_total,
                'payment_method': 'COD',  # cố định COD
            }
            return render(request, 'orders/confirm_cod_payment.html', context)
        else:
            return redirect('checkout')
    else:
        return redirect('checkout')

def confirm_cod_payment(request):
    if request.method != 'POST':
        return redirect('checkout')

    current_user = request.user
    order_number = request.POST.get('order_number')

    try:
        # Lấy đơn hàng vừa tạo ở bước place_order (is_ordered = False)
        order = Order.objects.get(user=current_user, order_number=order_number, is_ordered=False)
    except Order.DoesNotExist:
        return redirect('home')

    cart_items = CartItem.objects.filter(user=current_user)
    if not cart_items.exists():
        return redirect('store')

    # --- 1. TẠO PAYMENT CHO COD ---
    payment_id = f'COD-{order_number}'
    payment = Payment(
        user=current_user,
        payment_id=payment_id,
        payment_method='COD',
        amount_paid=order.order_total,
        status='Pending',   # hoặc 'Completed' tùy quy trình
    )
    payment.save()

    # --- 2. CẬP NHẬT ORDER LÀ ĐÃ ĐẶT ---
    order.payment = payment
    order.is_ordered = True
    order.save()

    # --- 3. CHUYỂN CART → ORDERPRODUCT & TRỪ STOCK ---
    for item in cart_items:
        orderproduct = OrderProduct()
        orderproduct.order_id = order.id
        orderproduct.payment = payment
        orderproduct.user_id = current_user.id
        orderproduct.product_id = item.product_id
        orderproduct.quantity = item.quantity
        orderproduct.product_price = item.product.price
        orderproduct.ordered = True
        orderproduct.save()

        # variations
        product_variation = item.variations.all()
        orderproduct.variations.set(product_variation)
        orderproduct.save()

        # trừ stock
        product = Product.objects.get(id=item.product_id)
        product.stock -= item.quantity
        product.save()

    # --- 4. XÓA CART ---
    CartItem.objects.filter(user=current_user).delete()

    # --- 5. GỬI EMAIL XÁC NHẬN ---
    mail_subject = 'Thank you for your order!'
    message = render_to_string('orders/order_received_email.html', {
        'user': current_user,
        'order': order,
    })
    to_email = current_user.email
    send_email = EmailMessage(mail_subject, message, to=[to_email])
    send_email.send()

    # --- 6. CHUYỂN SANG order_complete (GET, có query string) ---
    return redirect(
        f'/orders/order_complete/?order_number={order.order_number}&payment_id={payment.payment_id}'
    )


def order_complete(request):
    order_number = request.GET.get('order_number')
    transID = request.GET.get('payment_id')

    try:
        order = Order.objects.get(order_number=order_number, is_ordered=True)
        ordered_products = OrderProduct.objects.filter(order_id=order.id)

        subtotal = 0
        # Thêm item_total cho từng sản phẩm
        products_with_total = []
        for item in ordered_products:
            item.item_total = item.product_price * item.quantity  # ← THÊM DÒNG NÀY
            subtotal += item.item_total
            products_with_total.append(item)

        payment = Payment.objects.get(payment_id=transID)

        context = {
            'order': order,
            'ordered_products': products_with_total,  # ← ĐỔI TÊN
            'order_number': order.order_number,
            'transID': payment.payment_id,
            'payment': payment,
            'subtotal': subtotal,
        }
        return render(request, 'orders/order_complete.html', context)
    except (Payment.DoesNotExist, Order.DoesNotExist):
        return redirect('home')



from django.contrib.auth.decorators import login_required


@login_required(login_url='login')
def order_detail(request, order_number):
    user = request.user

    try:
        # Lấy đơn hàng theo order_number
        order = Order.objects.get(order_number=order_number, is_ordered=True)

        # Kiểm tra quyền: chỉ admin/staff hoặc chủ đơn hàng mới xem được
        if user.role not in ['admin', 'staff'] and order.user != user:
            return redirect('dashboard')

        # Xử lý POST request để cập nhật status (chỉ admin/staff)
        if request.method == 'POST' and user.role in ['admin', 'staff']:
            new_status = request.POST.get('status')
            if new_status in ['New', 'Accepted', 'Completed', 'Cancelled']:
                order.status = new_status
                order.save()
                messages.success(request, f'Order status updated to {new_status}')
                return redirect('order_detail', order_number=order_number)

        # Lấy các sản phẩm trong đơn hàng
        order_items = OrderProduct.objects.filter(order=order)

        # Tính subtotal
        subtotal = 0
        for item in order_items:
            subtotal += item.product_price * item.quantity

        context = {
            'order': order,
            'order_items': order_items,
            'subtotal': subtotal,
        }
        return render(request, 'orders/order_detail.html', context)

    except Order.DoesNotExist:
        return redirect('dashboard')
