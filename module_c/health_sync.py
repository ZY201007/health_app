"""
模块C - 健康数据同步服务

功能：
  1. 穿戴设备数据同步（Apple Health / 小米手环 / 华为健康 等）
  2. 第三方健康平台数据同步（Keep / Strava / 悦跑圈 等）
  3. 同步失败自动重试机制（指数退避策略）
  4. 同步状态查询与同步历史记录
"""

import time
import logging
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional
from dataclasses import dataclass, field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ModuleC.HealthSync")


# ============================================================
# 枚举与数据模型
# ============================================================

class SyncSourceType(Enum):
    """同步来源类型"""
    WEARABLE_APPLE = "apple_health"
    WEARABLE_XIAOMI = "xiaomi_band"
    WEARABLE_HUAWEI = "huawei_health"
    WEARABLE_FITBIT = "fitbit"
    PLATFORM_KEEP = "keep"
    PLATFORM_STRAVA = "strava"
    PLATFORM_YUEPAO = "yuepao"
    UNKNOWN = "unknown"


class SyncStatus(Enum):
    """同步状态"""
    PENDING = "pending"         # 等待同步
    SYNCING = "syncing"         # 同步中
    SUCCESS = "success"         # 同步成功
    FAILED = "failed"           # 同步失败
    CANCELLED = "cancelled"     # 已取消


class RetryPolicy(Enum):
    """重试策略"""
    EXPONENTIAL_BACKOFF = "exponential_backoff"
    FIXED_INTERVAL = "fixed_interval"


@dataclass
class SyncConfig:
    """同步配置"""
    source_type: SyncSourceType
    max_retry_count: int = 3                      # 最大重试次数
    retry_policy: RetryPolicy = RetryPolicy.EXPONENTIAL_BACKOFF
    base_delay_seconds: float = 2.0               # 基础延迟时间(秒)
    max_delay_seconds: float = 60.0               # 最大延迟时间(秒)
    timeout_seconds: float = 30.0                 # 单次同步超时(秒)
    auto_sync_enabled: bool = True                # 是否启用自动同步
    auto_sync_interval_hours: int = 6             # 自动同步间隔(小时)

    def get_retry_delay(self, attempt: int) -> float:
        """计算第N次重试的等待时间（指数退避）"""
        if self.retry_policy == RetryPolicy.EXPONENTIAL_BACKOFF:
            delay = self.base_delay_seconds * (2 ** (attempt - 1))
            return min(delay, self.max_delay_seconds)
        else:
            return self.base_delay_seconds


@dataclass
class SyncRecord:
    """单次同步记录"""
    record_id: str
    user_id: str
    source_type: SyncSourceType
    status: SyncStatus
    started_at: datetime
    completed_at: Optional[datetime] = None
    retry_count: int = 0
    data_synced_count: int = 0                    # 同步的数据条数
    error_message: Optional[str] = None
    next_retry_at: Optional[datetime] = None


@dataclass
class SyncedHealthData:
    """从穿戴设备/平台同步来的健康数据"""
    user_id: str
    source_type: SyncSourceType
    step_count: int = 0                           # 步数
    heart_rate_avg: int = 0                       # 平均心率
    heart_rate_max: int = 0                       # 最大心率
    sleep_duration_minutes: int = 0               # 睡眠时长(分钟)
    sleep_deep_minutes: int = 0                   # 深睡时长(分钟)
    sleep_light_minutes: int = 0                  # 浅睡时长(分钟)
    calories_burned: float = 0.0                  # 消耗卡路里
    blood_oxygen: float = 0.0                     # 血氧饱和度(%)
    sync_time: datetime = field(default_factory=datetime.now)
    raw_data: dict = field(default_factory=dict)  # 原始数据


# ============================================================
# 健康数据同步服务
# ============================================================

class HealthSyncService:
    """
    健康数据同步服务

    负责从穿戴设备和第三方健康平台拉取用户健康数据，
    支持失败重试和同步状态管理。
    """

    def __init__(self, user_profile_service, exercise_service):
        """
        初始化服务

        Args:
            user_profile_service: IModuleAUserProfile 实例（模块A接口）
            exercise_service: IModuleBExerciseService 实例（模块B接口）
        """
        self._user_service = user_profile_service
        self._exercise_service = exercise_service
        self._sync_records: dict[str, SyncRecord] = {}     # record_id -> SyncRecord
        self._synced_data: dict[str, list[SyncedHealthData]] = {}  # user_id -> [data]
        self._sync_configs: dict[str, list[SyncConfig]] = {}       # user_id -> [config]

    # -------- 同步配置管理 --------

    def add_sync_source(self, user_id: str, config: SyncConfig) -> None:
        """为用户添加一个同步数据源"""
        if user_id not in self._sync_configs:
            self._sync_configs[user_id] = []
        # 避免重复添加
        existing = [c for c in self._sync_configs[user_id]
                    if c.source_type == config.source_type]
        if not existing:
            self._sync_configs[user_id].append(config)
            logger.info(f"用户 {user_id} 添加同步源: {config.source_type.value}")

    def remove_sync_source(self, user_id: str, source_type: SyncSourceType) -> None:
        """移除用户的同步数据源"""
        if user_id in self._sync_configs:
            self._sync_configs[user_id] = [
                c for c in self._sync_configs[user_id]
                if c.source_type != source_type
            ]

    def get_sync_sources(self, user_id: str) -> list[SyncConfig]:
        """获取用户已配置的同步源列表"""
        return self._sync_configs.get(user_id, [])

    # -------- 数据同步核心逻辑 --------

    def sync_all_sources(self, user_id: str) -> dict[SyncSourceType, SyncStatus]:
        """
        同步用户所有已配置的数据源

        Returns:
            {source_type: SyncStatus} 各数据源的同步结果
        """
        health_profile = self._user_service.get_health_profile(user_id)
        configs = self._sync_configs.get(user_id, [])

        results = {}
        for config in configs:
            status = self.sync_single_source(user_id, config.source_type)
            results[config.source_type] = status

        return results

    def sync_single_source(self, user_id: str,
                           source_type: SyncSourceType) -> SyncStatus:
        """
        同步单个数据源（带重试机制）

        Args:
            user_id: 用户ID
            source_type: 同步来源类型

        Returns:
            SyncStatus: 最终同步状态
        """
        config = self._get_sync_config(user_id, source_type)
        if config is None:
            logger.warning(f"用户 {user_id} 未配置同步源 {source_type.value}")
            return SyncStatus.CANCELLED

        record = SyncRecord(
            record_id=self._generate_record_id(user_id, source_type),
            user_id=user_id,
            source_type=source_type,
            status=SyncStatus.SYNCING,
            started_at=datetime.now()
        )
        self._sync_records[record.record_id] = record

        for attempt in range(1, config.max_retry_count + 2):
            try:
                logger.info(f"同步尝试 {attempt}: user={user_id}, "
                            f"source={source_type.value}")

                # 模拟实际同步操作（对接第三方API）
                synced_data = self._do_sync(user_id, source_type,
                                            config.timeout_seconds)

                # 存储同步结果
                if user_id not in self._synced_data:
                    self._synced_data[user_id] = []
                self._synced_data[user_id].append(synced_data)

                record.status = SyncStatus.SUCCESS
                record.completed_at = datetime.now()
                record.retry_count = attempt - 1
                record.data_synced_count = 1
                logger.info(f"同步成功: user={user_id}, source={source_type.value}")
                return SyncStatus.SUCCESS

            except SyncNetworkError as e:
                if attempt <= config.max_retry_count:
                    delay = config.get_retry_delay(attempt)
                    record.next_retry_at = datetime.now() + timedelta(seconds=delay)
                    logger.warning(f"网络错误，{delay:.1f}秒后重试 (attempt={attempt}): {e}")
                    time.sleep(delay)  # 实际场景中应使用异步定时器
                else:
                    record.status = SyncStatus.FAILED
                    record.completed_at = datetime.now()
                    record.retry_count = config.max_retry_count
                    record.error_message = f"超过最大重试次数: {str(e)}"
                    logger.error(f"同步最终失败: {record.error_message}")
                    return SyncStatus.FAILED

            except SyncAuthError as e:
                record.status = SyncStatus.FAILED
                record.completed_at = datetime.now()
                record.error_message = f"授权失败: {str(e)}"
                logger.error(record.error_message)
                return SyncStatus.FAILED

            except SyncDataParseError as e:
                record.status = SyncStatus.FAILED
                record.completed_at = datetime.now()
                record.error_message = f"数据解析失败: {str(e)}"
                logger.error(record.error_message)
                return SyncStatus.FAILED

            except Exception as e:
                record.status = SyncStatus.FAILED
                record.completed_at = datetime.now()
                record.error_message = f"未知错误: {str(e)}"
                logger.error(record.error_message)
                return SyncStatus.FAILED

        return SyncStatus.FAILED

    def _do_sync(self, user_id: str, source_type: SyncSourceType,
                 timeout: float) -> SyncedHealthData:
        """
        执行实际的数据同步操作

        模拟对接不同穿戴设备和健康平台的API。
        实际项目中，此方法应：
          - Apple Health: 通过 HealthKit API
          - 小米手环: 通过小米健康云 API
          - Keep/Strava: 通过 OAuth + REST API
        """
        # 模拟API调用耗时
        time.sleep(0.5)

        # 根据不同来源返回模拟数据
        if source_type in (SyncSourceType.WEARABLE_APPLE, SyncSourceType.WEARABLE_XIAOMI,
                           SyncSourceType.WEARABLE_HUAWEI, SyncSourceType.WEARABLE_FITBIT):
            return SyncedHealthData(
                user_id=user_id,
                source_type=source_type,
                step_count=8500,
                heart_rate_avg=72,
                heart_rate_max=145,
                sleep_duration_minutes=420,
                sleep_deep_minutes=120,
                sleep_light_minutes=250,
                calories_burned=320.5,
                blood_oxygen=98.0,
            )
        elif source_type in (SyncSourceType.PLATFORM_KEEP, SyncSourceType.PLATFORM_STRAVA,
                             SyncSourceType.PLATFORM_YUEPAO):
            return SyncedHealthData(
                user_id=user_id,
                source_type=source_type,
                step_count=0,
                heart_rate_avg=68,
                heart_rate_max=155,
                calories_burned=480.0,
            )
        else:
            return SyncedHealthData(user_id=user_id, source_type=source_type)

    # -------- 同步状态查询 --------

    def get_sync_status(self, user_id: str, source_type: SyncSourceType) -> SyncStatus:
        """查询指定同步源的最新同步状态"""
        records = [r for r in self._sync_records.values()
                   if r.user_id == user_id and r.source_type == source_type]
        if not records:
            return SyncStatus.PENDING
        return max(records, key=lambda r: r.started_at).status

    def get_sync_history(self, user_id: str,
                         page: int = 1,
                         page_size: int = 20) -> list[SyncRecord]:
        """获取用户的同步历史记录（分页）"""
        records = [r for r in self._sync_records.values() if r.user_id == user_id]
        records.sort(key=lambda r: r.started_at, reverse=True)
        start = (page - 1) * page_size
        return records[start:start + page_size]

    def get_latest_synced_data(self, user_id: str) -> Optional[SyncedHealthData]:
        """获取用户最近一次同步成功的健康数据"""
        data_list = self._synced_data.get(user_id, [])
        if not data_list:
            return None
        return max(data_list, key=lambda d: d.sync_time)

    def get_all_synced_data(self, user_id: str) -> list[SyncedHealthData]:
        """获取用户所有已同步的健康数据"""
        return self._synced_data.get(user_id, [])

    # -------- 内部辅助 --------

    def _get_sync_config(self, user_id: str,
                         source_type: SyncSourceType) -> Optional[SyncConfig]:
        configs = self._sync_configs.get(user_id, [])
        for c in configs:
            if c.source_type == source_type:
                return c
        return None

    @staticmethod
    def _generate_record_id(user_id: str, source_type: SyncSourceType) -> str:
        ts = datetime.now().strftime("%Y%m%d%H%M%S%f")
        return f"sync_{user_id}_{source_type.value}_{ts}"


# ============================================================
# 自定义异常类
# ============================================================

class SyncError(Exception):
    """同步异常基类"""
    pass

class SyncNetworkError(SyncError):
    """网络连接失败（可重试）"""
    pass

class SyncAuthError(SyncError):
    """授权/认证失败（不可重试）"""
    pass

class SyncDataParseError(SyncError):
    """数据解析失败（不可重试）"""
    pass
