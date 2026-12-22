"""Utilidades de auditoría (RF-08): registra eventos relevantes sin almacenar secretos."""
import ipaddress

from .models import AuditLog

SENSITIVE_KEYS = frozenset({
    "password", "password1", "password2", "old_password", "new_password1", "new_password2",
    "secret", "secret_key", "token", "csrfmiddlewaretoken", "sessionid", "authorization",
})


def client_ip(request):
    """Extrae una IP válida del request (o None si no es válida/disponible)."""
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    candidate = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def safe_field_list(fields):
    """Formatea una lista de nombres de campos evitando exponer valores y marcando campos sensibles."""
    cleaned = []
    for name in fields:
        lowered = str(name).lower()
        if any(k in lowered for k in SENSITIVE_KEYS):
            cleaned.append(f"{name} (valor omitido)")
        else:
            cleaned.append(str(name))
    return ", ".join(cleaned)


def record_audit(
    action,
    *,
    actor=None,
    actor_username="",
    target=None,
    target_model="",
    target_id="",
    target_repr="",
    details="",
    request=None,
):
    """Guarda un registro en AuditLog garantizando que nunca se almacenen contraseñas ni secretos."""
    user = actor if (actor is not None and getattr(actor, "is_authenticated", False)) else None
    username = actor_username or (user.get_username() if user else "")
    if target is not None:
        meta = getattr(target, "_meta", None)
        if not target_model and meta is not None:
            target_model = f"{meta.app_label}.{meta.object_name}"
        if not target_id and getattr(target, "pk", None) is not None:
            target_id = str(target.pk)
        if not target_repr:
            target_repr = str(target)[:200]
    return AuditLog.objects.create(
        actor=user,
        actor_username=username[:150],
        action=action,
        target_model=target_model[:80],
        target_id=str(target_id)[:64],
        target_repr=target_repr[:200],
        details=details[:1000],
        ip_address=client_ip(request),
    )
