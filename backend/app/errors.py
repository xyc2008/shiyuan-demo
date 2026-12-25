class ApiError(Exception):
    """统一错误出口：HTTP 状态码 + 业务错误码 + 给老人看的中文提示。"""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
