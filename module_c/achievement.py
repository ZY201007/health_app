"""
模块C - 成就分享服务

功能：
  1. 成绩摘要统计（基于运动历史和健康数据）
  2. 海报自动生成（含用户头像、统计数据和背景图）
  3. 社交分享功能（微信/微博/朋友圈/保存本地）
  4. 成就徽章系统
"""

import logging
import base64
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional
from dataclasses import dataclass, field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ModuleC.Achievement")


# ============================================================
# 枚举与数据模型
# ============================================================


class SharePlatform(Enum):
    """分享平台"""
    WECHAT_FRIEND = "wechat_friend"       # 微信好友
    WECHAT_MOMENTS = "wechat_moments"     # 微信朋友圈
    WEIBO = "weibo"                       # 微博
    QQ = "qq"                             # QQ
    SAVE_TO_ALBUM = "save_to_album"       # 保存到相册
    COPY_LINK = "copy_link"               # 复制链接


class AchievementBadge(Enum):
    """成就徽章"""
    FIRST_RUN = ("first_run", "初次起跑", "完成第一次运动")
    TEN_KM = ("ten_km", "十公里达人", "累计跑步距离达到10公里")
    HUNDRED_KM = ("hundred_km", "百公里战士", "累计跑步距离达到100公里")
    THIRTY_DAYS = ("thirty_days", "月跑先锋", "连续30天运动打卡")
    WEIGHT_LOSS = ("weight_loss", "减脂达人", "减重5公斤以上")
    MARATHON = ("marathon", "马拉松选手", "完成一次半程马拉松距离")
    MORNING_BIRD = ("morning_bird", "早鸟勋章", "累计20次早晨6点前运动")
    CENTURY_CLUB = ("century_club", "百年俱乐部", "累计运动时长100小时")


@dataclass
class Achievement:
    """成就"""
    badge: AchievementBadge
    earned_at: datetime = field(default_factory=datetime.now)
    is_new: bool = True                # 是否为新获得（未查看）


@dataclass
class AchievementSummary:
    """成绩摘要"""
    user_id: str
    nickname: str
    avatar_url: str
    total_distance_km: float
    total_duration_hours: float
    total_calories: float
    total_sessions: int
    best_pace: float                   # 最佳配速 (min/km)
    longest_distance_km: float         # 单次最长距离
    current_streak_days: int           # 当前连续运动天数
    bmi: float
    badges: list[AchievementBadge] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.now)


@dataclass
class PosterConfig:
    """海报配置"""
    width: int = 750                     # 海报宽度(px)
    height: int = 1334                   # 海报高度(px)
    background_color: str = "#1a1a2e"    # 背景色
    accent_color: str = "#e94560"        # 强调色
    text_color: str = "#ffffff"          # 文字色
    subtitle_color: str = "#a0a0b0"      # 副文字色
    include_qr_code: bool = True         # 是否包含二维码
    slogan: str = "每一步都算数"          # 海报口号


@dataclass
class ShareResult:
    """分享结果"""
    success: bool
    platform: SharePlatform
    shared_at: datetime = field(default_factory=datetime.now)
    error_message: Optional[str] = None
    share_url: Optional[str] = None


# ============================================================
# 成就分享服务
# ============================================================

class AchievementService:
    """
    成就分享服务

    负责统计用户成绩、生成分享海报、管理成就徽章。
    依赖模块A（用户资料）和模块B（运动数据），仅通过接口消费。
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
        self._badges: dict[str, list[Achievement]] = {}       # user_id -> [Achievement]
        self._share_history: dict[str, list[ShareResult]] = {}  # user_id -> [ShareResult]

    # -------- 成绩摘要 --------

    def generate_summary(self, user_id: str,
                         period_days: int = 30) -> AchievementSummary:
        """
        生成用户成绩摘要

        依赖：
          - 模块A: 获取用户资料和健康档案
          - 模块B: 获取运动成绩摘要和历史记录

        Args:
            user_id: 用户ID
            period_days: 统计周期（天数）
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=period_days)

        # 仅通过接口获取数据（不侵入模块A/B内部）
        profile = self._user_service.get_user_profile()
        health = self._user_service.get_health_profile(user_id)
        summary = self._exercise_service.get_exercise_summary(
            user_id, start_date, end_date
        )
        history = self._exercise_service.get_exercise_history(user_id, page=1, page_size=100)

        # 统计最佳配速和最长距离
        best_pace = 99.0
        longest_distance = 0.0
        for record in history:
            if record.avg_pace > 0 and record.avg_pace < best_pace:
                best_pace = record.avg_pace
            if record.distance_meters > longest_distance:
                longest_distance = record.distance_meters

        if best_pace == 99.0:
            best_pace = 0.0

        # 统计连续运动天数
        streak = self._calculate_streak(history)

        # 检查新成就
        new_badges = self._check_badges(user_id, summary, history, health)

        return AchievementSummary(
            user_id=user_id,
            nickname=profile.nickname,
            avatar_url=profile.avatar_url,
            total_distance_km=round(summary.total_distance_meters / 1000, 2),
            total_duration_hours=round(summary.total_duration_seconds / 3600, 1),
            total_calories=round(summary.total_calories, 1),
            total_sessions=summary.total_sessions,
            best_pace=round(best_pace, 1),
            longest_distance_km=round(longest_distance / 1000, 2),
            current_streak_days=streak,
            bmi=health.bmi if health else 0.0,
            badges=new_badges,
        )

    def _calculate_streak(self, history: list) -> int:
        """计算连续运动天数"""
        if not history:
            return 0

        dates = set()
        for record in history:
            dates.add(record.start_time.strftime("%Y-%m-%d"))

        sorted_dates = sorted(dates, reverse=True)
        today = datetime.now().strftime("%Y-%m-%d")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        # 今天或昨天有运动才算连续
        if sorted_dates[0] not in (today, yesterday):
            return 0

        streak = 1
        for i in range(1, len(sorted_dates)):
            d1 = datetime.strptime(sorted_dates[i-1], "%Y-%m-%d")
            d2 = datetime.strptime(sorted_dates[i], "%Y-%m-%d")
            if (d1 - d2).days == 1:
                streak += 1
            else:
                break
        return streak

    def _check_badges(self, user_id: str, summary, history: list,
                      health) -> list[AchievementBadge]:
        """检查并授予新成就徽章"""
        earned = [a.badge for a in self._badges.get(user_id, [])]
        new = []

        checks = [
            (AchievementBadge.FIRST_RUN,
             summary.total_sessions >= 1),
            (AchievementBadge.TEN_KM,
             summary.total_distance_meters >= 10000),
            (AchievementBadge.HUNDRED_KM,
             summary.total_distance_meters >= 100000),
            (AchievementBadge.THIRTY_DAYS,
             self._calculate_streak(history) >= 30),
            (AchievementBadge.MARATHON,
             any(r.distance_meters >= 21097 for r in history)),
        ]

        for badge, condition in checks:
            if condition and badge not in earned:
                self._award_badge(user_id, badge)
                new.append(badge)

        return [b for ach in self._badges.get(user_id, [])
                for b in [ach.badge] if ach.is_new] if user_id in self._badges else new

    def _award_badge(self, user_id: str, badge: AchievementBadge) -> None:
        """授予成就徽章"""
        if user_id not in self._badges:
            self._badges[user_id] = []
        achievement = Achievement(badge=badge, is_new=True)
        self._badges[user_id].append(achievement)
        logger.info(f"新成就解锁: user={user_id}, badge={badge.value[1]}")

    # -------- 徽章管理 --------

    def get_badges(self, user_id: str) -> list[Achievement]:
        """获取用户所有成就徽章"""
        return self._badges.get(user_id, [])

    def mark_badge_seen(self, user_id: str, badge: AchievementBadge) -> None:
        """标记成就为已查看"""
        for ach in self._badges.get(user_id, []):
            if ach.badge == badge:
                ach.is_new = False

    def get_new_badge_count(self, user_id: str) -> int:
        """获取未查看的新成就数量"""
        return sum(1 for ach in self._badges.get(user_id, []) if ach.is_new)

    # -------- 海报生成 --------

    def generate_poster(self, user_id: str,
                        config: Optional[PosterConfig] = None) -> str:
        """
        生成分享海报

        生成一张包含以下内容的海报图片：
          - 用户头像和昵称
          - 成绩统计数据（总距离、总时长、卡路里）
          - 成就徽章展示
          - 二维码（跳转应用下载页）
          - 口号标语

        Returns:
            base64编码的海报图片数据
        """
        if config is None:
            config = PosterConfig()

        summary = self.generate_summary(user_id)

        # 实际项目中这里会调用图像处理库（如Pillow/Cairo）生成海报
        # 此处返回模拟的海报数据
        poster_data = self._render_poster(summary, config)

        logger.info(f"海报生成成功: user={user_id}, size={config.width}x{config.height}")
        return poster_data

    def _render_poster(self, summary: AchievementSummary,
                       config: PosterConfig) -> str:
        """
        渲染海报图片

        实际项目中应使用 Pillow / Cairo / Canvas API 渲染。
        本文返回base64编码的模拟数据。
        """
        # 模拟海报二进制数据
        mock_pixel_data = bytearray(config.width * config.height * 3)
        return base64.b64encode(mock_pixel_data).decode("utf-8")

    # -------- 分享功能 --------

    def share_achievement(self, user_id: str,
                          platform: SharePlatform,
                          poster_base64: Optional[str] = None) -> ShareResult:
        """
        分享成绩到社交平台

        Args:
            user_id: 用户ID
            platform: 目标分享平台
            poster_base64: 海报图片（可选，不传则自动生成）

        Returns:
            ShareResult: 分享结果
        """
        # 如果没有提供海报，自动生成
        if poster_base64 is None:
            poster_base64 = self.generate_poster(user_id)

        try:
            result = self._do_share(user_id, platform, poster_base64)

            # 记录分享历史
            if user_id not in self._share_history:
                self._share_history[user_id] = []
            self._share_history[user_id].append(result)

            logger.info(f"分享成功: user={user_id}, platform={platform.value}")
            return result

        except ShareNetworkError as e:
            result = ShareResult(
                success=False,
                platform=platform,
                error_message=f"网络错误: {str(e)}"
            )
            logger.error(f"分享失败(网络): {str(e)}")
            return result

        except SharePermissionError as e:
            result = ShareResult(
                success=False,
                platform=platform,
                error_message=f"权限不足: {str(e)}"
            )
            logger.warning(f"分享失败(权限): {str(e)}")
            return result

        except Exception as e:
            result = ShareResult(
                success=False,
                platform=platform,
                error_message=f"未知错误: {str(e)}"
            )
            logger.error(f"分享失败(未知): {str(e)}")
            return result

    def _do_share(self, user_id: str, platform: SharePlatform,
                  poster_base64: str) -> ShareResult:
        """
        执行实际分享操作

        实际项目中根据不同平台调用对应的SDK：
          - 微信: 微信开放平台SDK
          - 微博: 微博开放平台API
          - QQ: QQ互联SDK
        """
        share_urls = {
            SharePlatform.WECHAT_FRIEND: "weixin://dl/moments?image=",
            SharePlatform.WECHAT_MOMENTS: "weixin://dl/moments?image=",
            SharePlatform.WEIBO: "https://weibo.com/share?image=",
            SharePlatform.QQ: "https://connect.qq.com/share?image=",
            SharePlatform.SAVE_TO_ALBUM: "local://album",
            SharePlatform.COPY_LINK: "https://health-app.com/share/achievement/",
        }

        return ShareResult(
            success=True,
            platform=platform,
            share_url=share_urls.get(platform, "")
        )

    def get_share_history(self, user_id: str) -> list[ShareResult]:
        """获取用户的分享历史"""
        return self._share_history.get(user_id, [])

    def save_poster_to_local(self, user_id: str,
                             poster_base64: Optional[str] = None) -> str:
        """
        保存海报到本地相册

        Returns:
            保存路径
        """
        if poster_base64 is None:
            poster_base64 = self.generate_poster(user_id)

        # 模拟保存到本地
        save_path = f"/storage/photos/health_app/poster_{user_id}_{int(datetime.now().timestamp())}.png"
        logger.info(f"海报已保存: {save_path}")
        return save_path


# ============================================================
# 自定义异常类
# ============================================================

class AchievementError(Exception):
    """成就模块异常基类"""
    pass

class ShareNetworkError(AchievementError):
    """分享网络错误"""
    pass

class SharePermissionError(AchievementError):
    """分享权限不足"""
    pass

class PosterGenerationError(AchievementError):
    """海报生成失败"""
    pass
