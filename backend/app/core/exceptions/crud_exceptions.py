from app.core.exceptions.base_exception import AppError


class CRUDError(AppError):
    status_code = 500
    detail = "CRUD operation failed"

    def __init__(self, model_name: str, id_: int | str | None = None):
        id_str = str(id_) if id_ is not None else "unknown"
        super().__init__(detail=f"{model_name} (id={id_str}): {self.__class__.detail}")


class ObjectNotFoundError(CRUDError):
    status_code = 404
    detail = "Object not found"


class DuplicateKeyError(CRUDError):
    status_code = 409
    detail = "Duplicate key violation"


class DatabaseError(CRUDError):
    status_code = 500
    detail = "Unable to connect to DB"
