# coupon/models.py
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.core.exceptions import ValidationError
from category.models import Category

class Coupon(models.Model):
    code = models.CharField(max_length=15, unique=True)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    discount = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(70)])
    active = models.BooleanField(default=False)

    APPLIES_TO_CHOICES = (
        ('ALL', 'Áp dụng cho TOÀN BỘ cửa hàng'),
        ('CATEGORY', 'Áp dụng cho NGÀNH HÀNG cụ thể'),
    )
    applies_to = models.CharField(
        max_length=10, choices=APPLIES_TO_CHOICES, default='ALL',
        help_text="Phạm vi áp dụng của mã giảm giá."
    )
    categories = models.ManyToManyField(
        Category, blank=True,
        help_text="Chọn ngành hàng được áp dụng (chỉ dùng khi applies_to = CATEGORY)."
    )

    class Meta:
        verbose_name = "Coupon Code"

    def __str__(self):
        return self.code

    # --- Validate ở admin/form ---
    def clean(self):
        super().clean()
        if self.applies_to == 'CATEGORY' and self.categories.count() == 0:
            raise ValidationError("Bạn chọn 'CATEGORY' thì phải chọn ít nhất 1 ngành hàng.")

    # --- Helper: kiểm tra sản phẩm có thuộc phạm vi coupon không ---
    def applies_to_product(self, product):
        if self.applies_to == 'ALL':
            return True
        # giả sử product có field ForeignKey 'category'
        return self.categories.filter(pk=getattr(product.category, "pk", None)).exists()

    # --- Helper: tính subtotal đủ điều kiện từ danh sách cart_items ---
    def eligible_subtotal(self, cart_items):
        subtotal = 0
        for ci in cart_items:
            if self.applies_to_product(ci.product):
                subtotal += ci.product.price * ci.quantity
        return subtotal
