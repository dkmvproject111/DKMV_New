from django.shortcuts import redirect
from django.utils import timezone
from django.contrib import messages
from .models import Coupon
from .forms import CouponCodeForm
from carts.models import CartItem, Cart
from carts.views import _cart_id


def _get_cart_items(request):
   if request.user.is_authenticated:
       return CartItem.objects.filter(user=request.user, is_active=True).select_related("product", "product__category")
   cart = Cart.objects.get(cart_id=_cart_id(request))
   return CartItem.objects.filter(cart=cart, is_active=True).select_related("product", "product__category")


def apply_coupon(request):
   if request.method != "POST":
       return redirect("cart")


   form = CouponCodeForm(request.POST)
   if not form.is_valid():
       messages.error(request, "Vui lòng nhập mã hợp lệ.")
       return redirect("cart")


   code = form.cleaned_data["code"]
   now = timezone.now()
   try:
       coupon = Coupon.objects.get(code__iexact=code)
   except Coupon.DoesNotExist:
       request.session.pop("coupon_id", None)
       request.session.pop("coupon_percent", None)
       messages.error(request, f"Mã “{code}” không tồn tại trên hệ thống.")
       return redirect("cart")


   if not coupon.active:
       request.session.pop("coupon_id", None); request.session.pop("coupon_percent", None)
       messages.error(request, f"Mã “{coupon.code}” hiện không hoạt động.")
       return redirect("cart")


   if coupon.valid_to and coupon.valid_to < now:
       request.session.pop("coupon_id", None); request.session.pop("coupon_percent", None)
       messages.error(request, f"Mã “{coupon.code}” đã hết hạn sử dụng.")
       return redirect("cart")


   if coupon.valid_from and coupon.valid_from > now:
       request.session.pop("coupon_id", None); request.session.pop("coupon_percent", None)
       messages.warning(request, f"Mã “{coupon.code}” chưa đến thời gian áp dụng.")
       return redirect("cart")


   # NEW: kiểm tra giỏ có SP thuộc phạm vi không
   cart_items = _get_cart_items(request)
   eligible_subtotal = coupon.eligible_subtotal(cart_items)
   if eligible_subtotal <= 0:
       request.session.pop("coupon_id", None); request.session.pop("coupon_percent", None)
       messages.warning(request, f"Mã “{coupon.code}” hợp lệ nhưng không áp dụng cho sản phẩm trong giỏ.")
       return redirect("cart")


   # OK -> set session


   request.session["coupon_id"] = coupon.id
   request.session["coupon_percent"] = int(coupon.discount)
   messages.success(
       request,
       f"Mã “{coupon.code}” áp dụng thành công: giảm {coupon.discount}% "
       + ("(toàn bộ cửa hàng)" if coupon.applies_to == "ALL" else "(ngành hàng chỉ định)")
   )
   return redirect("cart")
def remove_coupon(request):
   # Xóa coupon khỏi session
   request.session.pop("coupon_id", None)
   request.session.pop("coupon_percent", None)


   messages.info(request, "Đã bỏ mã giảm giá.")
   return redirect("cart")
