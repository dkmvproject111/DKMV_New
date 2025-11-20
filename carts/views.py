from django.shortcuts import render, redirect, get_object_or_404
from store.models import Product, Variation
from .models import Cart, CartItem
from django.core.exceptions import ObjectDoesNotExist
from django.contrib.auth.decorators import login_required

from coupon.forms import  CouponCodeForm
from coupon.models import Coupon


# Create your views here.
from django.http import HttpResponse

def _cart_id(request):
    cart = request.session.session_key
    if not cart:
        cart = request.session.create()
    return cart

def add_cart(request, product_id):
    current_user = request.user
    product = Product.objects.get(id=product_id)  # get the product

    # Nếu hết hàng → không cho thêm vào giỏ
    if product.stock <= 0:
        return redirect('cart')

    # --------------------------
    # USER ĐÃ ĐĂNG NHẬP
    # --------------------------
    if current_user.is_authenticated:
        product_variation = []
        if request.method == 'POST':
            for item in request.POST:
                key = item
                value = request.POST[key]

                try:
                    variation = Variation.objects.get(
                        product=product,
                        variation_category__iexact=key,
                        variation_value__iexact=value
                    )
                    product_variation.append(variation)
                except:
                    pass

        is_cart_item_exists = CartItem.objects.filter(product=product, user=current_user).exists()

        if is_cart_item_exists:
            cart_item = CartItem.objects.filter(product=product, user=current_user)
            ex_var_list = []
            id = []

            for item in cart_item:
                existing_variation = item.variations.all()
                ex_var_list.append(list(existing_variation))
                id.append(item.id)

            # ---- Nếu trùng variation → tăng số lượng ----
            if product_variation in ex_var_list:
                index = ex_var_list.index(product_variation)
                item_id = id[index]
                item = CartItem.objects.get(product=product, id=item_id)

                # ❗ Không cho vượt số lượng tồn kho
                if item.quantity < product.stock:
                    item.quantity += 1
                    item.save()
                # ngược lại: giữ nguyên không tăng

            # ---- Nếu khác variation → tạo dòng mới ----
            else:
                # nếu stock = 0 thì không tạo
                if product.stock <= 0:
                    return redirect('cart')

                item = CartItem.objects.create(product=product, quantity=1, user=current_user)
                if len(product_variation) > 0:
                    item.variations.clear()
                    item.variations.add(*product_variation)
                item.save()

        # ---- Nếu chưa có item nào → tạo mới ----
        else:
            if product.stock <= 0:
                return redirect('cart')

            cart_item = CartItem.objects.create(
                product=product,
                quantity=1,
                user=current_user,
            )
            if len(product_variation) > 0:
                cart_item.variations.clear()
                cart_item.variations.add(*product_variation)
            cart_item.save()

        return redirect('cart')

    # --------------------------
    # USER CHƯA ĐĂNG NHẬP (session cart)
    # --------------------------
    else:
        product_variation = []
        if request.method == 'POST':
            for item in request.POST:
                key = item
                value = request.POST[key]

                try:
                    variation = Variation.objects.get(
                        product=product,
                        variation_category__iexact=key,
                        variation_value__iexact=value
                    )
                    product_variation.append(variation)
                except:
                    pass

        try:
            cart = Cart.objects.get(cart_id=_cart_id(request))
        except Cart.DoesNotExist:
            cart = Cart.objects.create(cart_id=_cart_id(request))
        cart.save()

        is_cart_item_exists = CartItem.objects.filter(product=product, cart=cart).exists()

        if is_cart_item_exists:
            cart_item = CartItem.objects.filter(product=product, cart=cart)
            ex_var_list = []
            id = []

            for item in cart_item:
                existing_variation = item.variations.all()
                ex_var_list.append(list(existing_variation))
                id.append(item.id)

            # ---- Nếu trùng variation → tăng số lượng ----
            if product_variation in ex_var_list:
                index = ex_var_list.index(product_variation)
                item_id = id[index]
                item = CartItem.objects.get(product=product, id=item_id)

                # ❗ Không cho vượt stock
                if item.quantity < product.stock:
                    item.quantity += 1
                    item.save()

            else:
                # Nếu stock = 0 thì không tạo dòng mới
                if product.stock <= 0:
                    return redirect('cart')

                item = CartItem.objects.create(product=product, quantity=1, cart=cart)
                if len(product_variation) > 0:
                    item.variations.clear()
                    item.variations.add(*product_variation)
                item.save()

        else:
            # Nếu stock = 0 → không cho tạo
            if product.stock <= 0:
                return redirect('cart')

            cart_item = CartItem.objects.create(
                product=product,
                quantity=1,
                cart=cart,
            )
            if len(product_variation) > 0:
                cart_item.variations.clear()
                cart_item.variations.add(*product_variation)
            cart_item.save()

        return redirect('cart')




def remove_cart(request, product_id, cart_item_id):

    product = get_object_or_404(Product, id=product_id)
    try:
        if request.user.is_authenticated:
            cart_item = CartItem.objects.get(product=product, user=request.user, id=cart_item_id)
        else:
            cart = Cart.objects.get(cart_id=_cart_id(request))
            cart_item = CartItem.objects.get(product=product, cart=cart, id=cart_item_id)
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
        else:
            cart_item.delete()
    except:
        pass
    return redirect('cart')


def remove_cart_item(request, product_id, cart_item_id):
    product = get_object_or_404(Product, id=product_id)
    if request.user.is_authenticated:
        cart_item = CartItem.objects.get(product=product, user=request.user, id=cart_item_id)
    else:
        cart = Cart.objects.get(cart_id=_cart_id(request))
        cart_item = CartItem.objects.get(product=product, cart=cart, id=cart_item_id)
    cart_item.delete()
    return redirect('cart')



def _get_cart_items_qs(request):
    if request.user.is_authenticated:
        return CartItem.objects.filter(user=request.user, is_active=True).select_related("product", "product__category")
    cart = Cart.objects.get(cart_id=_cart_id(request))
    return CartItem.objects.filter(cart=cart, is_active=True).select_related("product", "product__category")

def cart(request, total=0, quantity=0, cart_items=None):
    try:
        cart_items = _get_cart_items_qs(request)
        for ci in cart_items:
            total += ci.product.price * ci.quantity
            quantity += ci.quantity

        coupon_id = request.session.get("coupon_id")
        coupon_percent = int(request.session.get("coupon_percent", 0))
        discount_amount = 0

        if coupon_id and coupon_percent:
            try:
                coupon = Coupon.objects.get(pk=coupon_id, active=True)
                # CHANGED: chỉ giảm trên phần đủ điều kiện
                eligible_subtotal = coupon.eligible_subtotal(cart_items)
                discount_amount = round(eligible_subtotal * (coupon_percent/100), 2)
            except Coupon.DoesNotExist:
                coupon_percent = 0

        discounted_subtotal = max(total - discount_amount, 0)
        VAT = round(0.08 * discounted_subtotal, 2)
        grand_total = round(discounted_subtotal + VAT, 2)

    except Exception:
        cart_items = []
        coupon_percent = 0
        discount_amount = 0
        VAT = 0
        grand_total = 0

    context = {
        "total": total,
        "quantity": quantity,
        "cart_items": cart_items,
        "VAT": VAT,
        "grand_total": grand_total,
        "discount_percent": coupon_percent,
        "discount_amount": discount_amount,
        "coupon_form": CouponCodeForm(),
    }
    return render(request, "store/cart.html", context)

@login_required(login_url='login')
def checkout(request, total=0, quantity=0, cart_items=None):
    # dùng cùng công thức như trên để đảm bảo khớp
    cart_items = _get_cart_items_qs(request)
    for ci in cart_items:
        total += ci.product.price * ci.quantity
        quantity += ci.quantity

    coupon_id = request.session.get("coupon_id")
    coupon_percent = int(request.session.get("coupon_percent", 0))
    discount_amount = 0
    if coupon_id and coupon_percent:
        try:
            coupon = Coupon.objects.get(pk=coupon_id, active=True)
            eligible_subtotal = coupon.eligible_subtotal(cart_items)
            discount_amount = round(eligible_subtotal * (coupon_percent/100), 2)
        except Coupon.DoesNotExist:
            coupon_percent = 0

    discounted_subtotal = max(total - discount_amount, 0)
    VAT = round(0.08 * discounted_subtotal, 2)
    grand_total = round(discounted_subtotal + VAT, 2)

    context = {
        "total": total,
        "quantity": quantity,
        "cart_items": cart_items,
        "VAT": VAT,
        "grand_total": grand_total,
        "discount_percent": coupon_percent,
        "discount_amount": discount_amount,
    }
    return render(request, "store/checkout.html", context)