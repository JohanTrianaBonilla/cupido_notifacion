# notificacion_app/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db import transaction
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
import logging

from .models import notificacion

# --------------------------------------------------------
# Intentar importar los modelos externos de otras apps
# --------------------------------------------------------
try:
    from detallesLike.models import DetalleLike
except ImportError:
    DetalleLike = None  # Si la app no existe todavía, no rompemos nada

try:
    from match.models import Match
except ImportError:
    Match = None  # Igual con Match

# --------------------------------------------------------
# Configuración general de logging y capa de canales
# --------------------------------------------------------
logger = logging.getLogger(__name__)
channel_layer = get_channel_layer()

def _enviar_por_ws(user_obj, payload):
    """ Envía payload al grupo user_<id> si channel_layer está disponible. """
    if user_obj is None:
        return
    if channel_layer is None:
        logger.debug("Channel layer no configurado, no se envía WS")
        return
    try:
        async_to_sync(channel_layer.group_send)(
            f"user_{user_obj.id}",
            {"type": "notification.message", "data": payload}
        )
    except Exception:
        logger.exception("Error enviando notificación por channel_layer")

# --------------------------------------------------------
# Handler para DetalleLike (Like)
# --------------------------------------------------------
if DetalleLike is not None:
    @receiver(post_save, sender=DetalleLike)
    def crear_notificacion_desde_like(sender, instance, created, **kwargs):
        if not created:
            return

        usuario_emisor = getattr(instance, 'usuarioEmisor', None)
        usuario_receptor = getattr(instance, 'usuarioReceptor', None)

        if usuario_receptor is None:
            logger.warning("DetalleLike creado pero usuarioReceptor es None; no se crea notificación.")
            return

        nombre_emisor = getattr(usuario_emisor, 'username', 'Alguien')
        mensaje = f"{nombre_emisor} te dio like"

        notif = notificacion.objects.create(
            tipo=notificacion.EVENT_LIKE,
            mensaje=mensaje,
            usuario_destino=usuario_receptor
        )

        payload = {
            'id': notif.id,
            'tipo': notif.tipo,
            'mensaje': notif.mensaje,
            'fecha_envio': notif.fecha_envio.isoformat(),
        }

        try:
            transaction.on_commit(lambda: _enviar_por_ws(usuario_receptor, payload))
        except Exception:
            logger.exception("Error registrando on_commit para envío WS (like)")

# --------------------------------------------------------
# Handler para Match
# --------------------------------------------------------
if Match is not None:
    @receiver(post_save, sender=Match)
    def crear_notificacion_desde_match(sender, instance, created, **kwargs):
        if not created:
            return

        user_a = getattr(instance, 'usuarioA', None)
        user_b = getattr(instance, 'usuarioB', None)

        if user_a is not None:
            nombre_b = getattr(user_b, 'username', 'alguien')
            mensaje_a = f"Tienes un nuevo match con {nombre_b}"
            notif_a = notificacion.objects.create(
                tipo=notificacion.EVENT_MATCH,
                mensaje=mensaje_a,
                usuario_destino=user_a
            )
            payload_a = {
                'id': notif_a.id,
                'tipo': notif_a.tipo,
                'mensaje': notif_a.mensaje,
                'fecha_envio': notif_a.fecha_envio.isoformat(),
            }
            try:
                transaction.on_commit(lambda: _enviar_por_ws(user_a, payload_a))
            except Exception:
                logger.exception("Error registrando on_commit para envío WS (match -> A)")

        if user_b is not None:
            nombre_a = getattr(user_a, 'username', 'alguien')
            mensaje_b = f"Tienes un nuevo match con {nombre_a}"
            notif_b = notificacion.objects.create(
                tipo=notificacion.EVENT_MATCH,
                mensaje=mensaje_b,
                usuario_destino=user_b
            )
            payload_b = {
                'id': notif_b.id,
                'tipo': notif_b.tipo,
                'mensaje': notif_b.mensaje,
                'fecha_envio': notif_b.fecha_envio.isoformat(),
            }
            try:
                transaction.on_commit(lambda: _enviar_por_ws(user_b, payload_b))
            except Exception:
                logger.exception("Error registrando on_commit para envío WS (match -> B)")
