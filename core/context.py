from .access import is_manager
from accesos.policy import is_consultation, can_manage

def navigation(request):
    return {"manager": is_manager(request.user), "consultation": is_consultation(request.user), "manage_access": can_manage(request.user)}
