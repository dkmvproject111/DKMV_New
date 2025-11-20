
# Register your models here.
# coupon/admin.py
from django.contrib import admin
from django import forms
from .models import Coupon


class CouponAdminForm(forms.ModelForm):
   class Meta:
       model = Coupon
       fields = '__all__'


   def clean(self):
       cleaned = super().clean()
       applies_to = cleaned.get("applies_to")
       cats = cleaned.get("categories")
       if applies_to == "CATEGORY" and (not cats or cats.count() == 0):
           raise forms.ValidationError("Chọn ít nhất 1 Category khi áp dụng theo ngành hàng.")
       return cleaned


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
   form = CouponAdminForm
   list_display = ("code", "discount", "applies_to", "valid_from", "valid_to", "active")
   list_filter = ("active", "applies_to", "valid_from", "valid_to")
   search_fields = ("code",)
   filter_horizontal = ("categories",)
