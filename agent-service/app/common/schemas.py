"""公共 Schema

- BaseSchema：给所有响应模型加上 from_attributes，让 ORM 对象能直接转成 Schema
- PageResult[T]：通用分页结果，items 的类型由调用方指定
"""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    """所有响应 Schema 的基类：允许从 ORM 对象的属性取值。"""

    model_config = ConfigDict(from_attributes=True)


# 定义一个通用 泛型
T = TypeVar("T")


class PageResult(BaseSchema, Generic[T]):
    """通用分页结果"""

    items: list[T]
    page: int
    page_size: int
    total: int
