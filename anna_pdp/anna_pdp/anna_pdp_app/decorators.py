# decorators.py
from django.http import HttpResponseForbidden
from functools import wraps

def admin_required(view_func):
    """
    Декоратор: разрешает доступ только пользователям из группы 'admins' 
    или суперпользователям (is_superuser).
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated:
            if request.user.is_superuser or request.user.groups.filter(name='admins').exists():
                return view_func(request, *args, **kwargs)
        return HttpResponseForbidden("У вас нет прав администратора для доступа к этой странице.")
    return wrapper

def client_required(view_func):
    """
    Декоратор: разрешает доступ только авторизованным обычным пользователям.
    """
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and not request.user.is_superuser:
             # Можно добавить проверку, что пользователь не в группе admins, если нужно строгое разделение
            return view_func(request, *args, **kwargs)
        return HttpResponseForbidden("Доступ запрещен.")
    return wrapper