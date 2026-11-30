from __future__ import annotations

import sqlite3
from typing import Any

import pymysql
from loguru import logger

from core.config_loader import Config


class DBClient:
    """数据库客户端，支持 MySQL"""

    def __init__(
        self,
        host: str | None = None,
        port: int = 3306,
        user: str | None = None,
        password: str | None = None,
        database: str | None = None,
        charset: str = "utf8mb4",
        connect_timeout: int = 5,
        connection: Any | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.charset = charset
        self.connect_timeout = connect_timeout

        self._conn = connection
        # 若为 SQLite 测试连接，配置 Dict 形式的返回值
        if isinstance(self._conn, sqlite3.Connection):
            self._conn.row_factory = self._sqlite_dict_factory

    @classmethod
    def from_config(cls, config: Config) -> DBClient:
        """从 Config 对象初始化 DBClient。"""
        return cls(
            host=config.get_env("db.host"),
            port=config.get_env("db.port", 3306, cast=int),
            user=config.get_env("db.user"),
            password=config.get_env("db.password"),
            database=config.get_env("db.database"),
            charset=str(config.get_env("db.charset", "utf8mb4") or "utf8mb4"),
            connect_timeout=config.get_env("db.connect_timeout", 5, cast=int),
        )

    @staticmethod
    def _sqlite_dict_factory(cursor: sqlite3.Cursor, row: tuple) -> dict[str, Any]:
        """将 SQLite 游标结果转为字典"""
        return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}

    def validate_config(self) -> None:
        """校验配置字段是否齐全"""
        if not self.host or not self.user or not self.database:
            raise ValueError("数据库配置缺少必填字段")

    def _get_connection(self) -> Any:
        if self._conn is None:
            self.validate_config()
            logger.info("连接 MySQL 数据库：{}:{} / {}", self.host, self.port, self.database)
            self._conn = pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                charset=self.charset,
                connect_timeout=self.connect_timeout,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True,
            )
        return self._conn

    def ping(self) -> None:
        """检查数据库连接是否可用。"""
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            conn.execute("SELECT 1")
            return

        try:
            conn.ping()
        except Exception:
            # 连接已断开时重新建立，不使用已废弃的 reconnect 参数
            self.close()
            self._get_connection().ping()

    def get_placeholder(self) -> str:
        """返回当前数据库驱动对应的占位符，便于统一拼装 SQL。"""
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            return "?"
        return "%s"

    def _log_sql(self, sql: str, params: tuple | dict | None) -> None:
        """记录实际执行的 SQL；参数放 DEBUG，避免敏感值进入 INFO 日志。"""
        logger.info("执行 SQL：{}", " ".join(str(sql).split()))
        if params:
            logger.debug("SQL 参数：{}", params)

    def execute(self, sql: str, params: tuple | dict | None = None) -> int:
        """执行变更类 SQL，返回影响行数。"""
        self._log_sql(sql, params)
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            cursor = conn.cursor()
            cursor.execute(sql, params or ())
            conn.commit()
            rowcount = cursor.rowcount
        else:
            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                rowcount = cursor.rowcount

        logger.info("SQL 影响行数：{}", rowcount)
        return rowcount

    def fetch_all(self, sql: str, params: tuple | dict | None = None) -> list[dict[str, Any]]:
        """查询多条记录，返回字典列表。"""
        self._log_sql(sql, params)
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            cursor = conn.cursor()
            cursor.execute(sql, params or ())
            rows = cursor.fetchall()
        else:
            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                rows = cursor.fetchall()

        logger.debug("SQL 结果（{} 行）：{}", len(rows), rows)
        return rows

    def fetch_one(self, sql: str, params: tuple | dict | None = None) -> dict[str, Any] | None:
        """查询单条记录，返回字典。"""
        self._log_sql(sql, params)
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            cursor = conn.cursor()
            cursor.execute(sql, params or ())
            row = cursor.fetchone()
        else:
            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                row = cursor.fetchone()

        logger.debug("SQL 结果：{}", row)
        return row

    def fetch_value(self, sql: str, params: tuple | dict | None = None) -> Any:
        """查询单个值（例如 COUNT 的结果）。"""
        self._log_sql(sql, params)
        conn = self._get_connection()
        if isinstance(conn, sqlite3.Connection):
            # 取消掉 sqlite 的 Dict 返回值，用于直接返回 Tuple 获取首列
            old_factory = conn.row_factory
            conn.row_factory = None
            cursor = conn.cursor()
            cursor.execute(sql, params or ())
            row = cursor.fetchone()
            conn.row_factory = old_factory
            value = row[0] if row else None
        else:
            # 针对 PyMySQL 改用普通 Cursor，而非 DictCursor
            with conn.cursor(cursor=pymysql.cursors.Cursor) as cursor:
                cursor.execute(sql, params or ())
                row = cursor.fetchone()
                value = row[0] if row else None

        logger.info("SQL 结果：{}", value)
        return value

    def close(self) -> None:
        """关闭数据库连接。"""
        if self._conn:
            self._conn.close()
            self._conn = None
