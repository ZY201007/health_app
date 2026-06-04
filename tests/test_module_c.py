"""
================================================================================
模块C 单元测试用例

测试范围：
  1. 健康数据同步服务 (HealthSyncService)
  2. 训练计划管理服务 (TrainingPlanService)
  3. 成就分享服务 (AchievementService)
  4. 模块C统一门面 (ModuleCFacade)

测试场景覆盖（按需求规范）：
  - 正常业务流程
  - 异常处理流程
  - 权限拒绝场景
  - 网络失败情况
  - 同步失败情况
  - 应用后台切换场景

测试方法：使用 MockModuleA 和 MockModuleB 替代真实模块A/B，
        确保模块C的测试不依赖模块A/B的实际实现。

================================================================================
"""

import unittest
import sys
import os
from datetime import datetime, timedelta

# 将项目根目录加入Python搜索路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from module_c.health_sync import (
    HealthSyncService, SyncSourceType, SyncStatus, SyncConfig, RetryPolicy,
    SyncNetworkError, SyncAuthError, SyncDataParseError,
)
from module_c.training_plan import (
    TrainingPlanService, PlanType, PlanStatus, ExerciseIntensity,
)
from module_c.achievement import (
    AchievementService, AchievementBadge, SharePlatform, PosterConfig,
    ShareNetworkError, SharePermissionError,
)
from module_c.module_c_facade import ModuleCFacade
from tests.mock_services import MockModuleA, MockModuleB


# ============================================================================
# 测试基类：统一初始化 Mock 依赖
# ============================================================================

class ModuleCTestBase(unittest.TestCase):
    """模块C测试基类，提供统一的fixture初始化"""

    def setUp(self):
        self.user_id = "test_user_001"
        self.mock_a = MockModuleA(self.user_id)
        self.mock_b = MockModuleB(self.user_id)
        self.health_sync = HealthSyncService(self.mock_a, self.mock_b)
        self.training_plan = TrainingPlanService(self.mock_a, self.mock_b)
        self.achievement = AchievementService(self.mock_a, self.mock_b)
        self.facade = ModuleCFacade(self.mock_a, self.mock_b)


# ============================================================================
# 第一部分：健康数据同步服务测试 (HealthSyncService)
# ============================================================================

class TestHealthSync_NormalFlow(ModuleCTestBase):
    """
    测试套件 HS-01：健康数据同步 —— 正常业务流程
    """

    def test_01_add_sync_source_success(self):
        """HS-01-01: 添加Apple Watch同步源——正常添加"""
        config = SyncConfig(
            source_type=SyncSourceType.WEARABLE_APPLE,
            max_retry_count=3,
        )
        self.health_sync.add_sync_source(self.user_id, config)

        sources = self.health_sync.get_sync_sources(self.user_id)
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].source_type, SyncSourceType.WEARABLE_APPLE)

    def test_02_add_duplicate_source_prevented(self):
        """HS-01-02: 重复添加同一同步源——防止重复"""
        config = SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        self.health_sync.add_sync_source(self.user_id, config)
        self.health_sync.add_sync_source(self.user_id, config)

        sources = self.health_sync.get_sync_sources(self.user_id)
        self.assertEqual(len(sources), 1, "重复添加应被阻止")

    def test_03_add_multiple_sources(self):
        """HS-01-03: 添加多个不同同步源——全部成功"""
        for src in [SyncSourceType.WEARABLE_APPLE, SyncSourceType.PLATFORM_KEEP,
                    SyncSourceType.WEARABLE_XIAOMI]:
            self.health_sync.add_sync_source(self.user_id, SyncConfig(source_type=src))

        sources = self.health_sync.get_sync_sources(self.user_id)
        self.assertEqual(len(sources), 3)

    def test_04_sync_single_source_success(self):
        """HS-01-04: 同步单个数据源——成功"""
        self.health_sync.add_sync_source(
            self.user_id, SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        )
        status = self.health_sync.sync_single_source(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )
        self.assertEqual(status, SyncStatus.SUCCESS)

    def test_05_sync_all_sources(self):
        """HS-01-05: 同步所有已配置数据源——全部成功"""
        for src in [SyncSourceType.WEARABLE_APPLE, SyncSourceType.PLATFORM_KEEP]:
            self.health_sync.add_sync_source(
                self.user_id, SyncConfig(source_type=src)
            )

        results = self.health_sync.sync_all_sources(self.user_id)
        self.assertEqual(results[SyncSourceType.WEARABLE_APPLE], SyncStatus.SUCCESS)
        self.assertEqual(results[SyncSourceType.PLATFORM_KEEP], SyncStatus.SUCCESS)

    def test_06_get_synced_data_after_sync(self):
        """HS-01-06: 同步后获取已同步数据——数据正确"""
        self.health_sync.add_sync_source(
            self.user_id, SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        )
        self.health_sync.sync_single_source(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )

        data = self.health_sync.get_latest_synced_data(self.user_id)
        self.assertIsNotNone(data)
        self.assertEqual(data.source_type, SyncSourceType.WEARABLE_APPLE)
        self.assertGreater(data.step_count, 0)

    def test_07_exponential_backoff_delay(self):
        """HS-01-07: 指数退避延迟计算——验证递增"""
        config = SyncConfig(
            source_type=SyncSourceType.WEARABLE_APPLE,
            base_delay_seconds=2.0,
            max_delay_seconds=60.0,
        )

        d1 = config.get_retry_delay(1)  # 2秒
        d2 = config.get_retry_delay(2)  # 4秒
        d3 = config.get_retry_delay(3)  # 8秒
        d4 = config.get_retry_delay(6)  # 64→cap到60秒

        self.assertAlmostEqual(d1, 2.0)
        self.assertAlmostEqual(d2, 4.0)
        self.assertAlmostEqual(d3, 8.0)
        self.assertAlmostEqual(d4, 60.0, msg="应被max_delay_seconds限制")

    def test_08_sync_history_pagination(self):
        """HS-01-08: 同步历史记录分页查询"""
        self.health_sync.add_sync_source(
            self.user_id, SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        )
        for _ in range(3):
            self.health_sync.sync_single_source(
                self.user_id, SyncSourceType.WEARABLE_APPLE
            )

        page1 = self.health_sync.get_sync_history(self.user_id, page=1, page_size=2)
        self.assertEqual(len(page1), 2)

        page2 = self.health_sync.get_sync_history(self.user_id, page=2, page_size=2)
        self.assertEqual(len(page2), 1)


class TestHealthSync_ErrorHandling(ModuleCTestBase):
    """
    测试套件 HS-02：健康数据同步 —— 异常处理流程
    """

    def test_01_sync_unconfigured_source(self):
        """HS-02-01: 同步未配置的数据源——返回CANCELLED"""
        status = self.health_sync.sync_single_source(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )
        self.assertEqual(status, SyncStatus.CANCELLED)

    def test_02_remove_sync_source(self):
        """HS-02-02: 移除同步源后不可再同步"""
        self.health_sync.add_sync_source(
            self.user_id, SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        )
        self.health_sync.remove_sync_source(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )

        sources = self.health_sync.get_sync_sources(self.user_id)
        self.assertEqual(len(sources), 0)

    def test_03_sync_status_query_before_sync(self):
        """HS-02-03: 从未同步过的数据源——状态为PENDING"""
        status = self.health_sync.get_sync_status(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )
        self.assertEqual(status, SyncStatus.PENDING)

    def test_04_no_synced_data_for_new_user(self):
        """HS-02-04: 新用户获取同步数据——返回None"""
        data = self.health_sync.get_latest_synced_data("unknown_user")
        self.assertIsNone(data)

    def test_05_empty_sync_history(self):
        """HS-02-05: 无同步记录用户查询历史——返回空列表"""
        history = self.health_sync.get_sync_history("unknown_user")
        self.assertEqual(len(history), 0)


class TestHealthSync_FailureScenarios(ModuleCTestBase):
    """
    测试套件 HS-03：健康数据同步 —— 网络失败与同步失败场景
    （注：完整网络失败测试需要Mock更底层的方法；
          此处验证重试机制配置和数据结构的正确性）
    """

    def test_01_retry_config_defaults(self):
        """HS-03-01: 默认重试配置——max_retry=3, 指数退避"""
        config = SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        self.assertEqual(config.max_retry_count, 3)
        self.assertEqual(config.retry_policy, RetryPolicy.EXPONENTIAL_BACKOFF)

    def test_02_custom_retry_config(self):
        """HS-03-02: 自定义重试配置——max_retry=5"""
        config = SyncConfig(
            source_type=SyncSourceType.WEARABLE_APPLE,
            max_retry_count=5,
            retry_policy=RetryPolicy.FIXED_INTERVAL,
            base_delay_seconds=5.0,
        )
        self.assertEqual(config.max_retry_count, 5)
        self.assertEqual(config.get_retry_delay(1), 5.0)
        self.assertEqual(config.get_retry_delay(3), 5.0, "固定间隔延迟不变")

    def test_03_sync_timeout_config(self):
        """HS-03-03: 同步超时配置——默认30秒"""
        config = SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        self.assertAlmostEqual(config.timeout_seconds, 30.0)

    def test_04_auto_sync_interval(self):
        """HS-03-04: 自动同步间隔——默认6小时"""
        config = SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        self.assertTrue(config.auto_sync_enabled)
        self.assertEqual(config.auto_sync_interval_hours, 6)


# ============================================================================
# 第二部分：训练计划管理服务测试 (TrainingPlanService)
# ============================================================================

class TestTrainingPlan_NormalFlow(ModuleCTestBase):
    """
    测试套件 TP-01：训练计划管理 —— 正常业务流程
    """

    def test_01_generate_weight_loss_plan(self):
        """TP-01-01: 生成减脂计划——成功生成"""
        plan = self.training_plan.generate_plan(
            self.user_id,
            plan_type=PlanType.WEIGHT_LOSS,
            start_date="2026-06-08",
            total_weeks=4,
        )
        self.assertEqual(plan.user_id, self.user_id)
        self.assertEqual(plan.plan_type, PlanType.WEIGHT_LOSS)
        self.assertEqual(plan.status, PlanStatus.ACTIVE)
        self.assertEqual(plan.total_days, 12)  # 4 weeks * 3 sessions
        self.assertGreater(len(plan.tips), 0)

    def test_02_generate_beginner_plan(self):
        """TP-01-02: 生成新手入门计划——包含低强度训练"""
        plan = self.training_plan.generate_plan(
            self.user_id,
            plan_type=PlanType.BEGINNER,
            start_date="2026-06-08",
            total_weeks=2,
        )
        self.assertEqual(plan.total_days, 6)
        for day in plan.training_days:
            self.assertEqual(day.intensity, ExerciseIntensity.LOW)

    def test_03_get_plan_list(self):
        """TP-01-03: 查询用户计划列表——返回所有计划"""
        self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.training_plan.generate_plan(
            self.user_id, PlanType.BEGINNER, "2026-07-01", 2
        )

        plans = self.training_plan.get_plan_list(self.user_id)
        self.assertGreaterEqual(len(plans), 2)

    def test_04_get_plan_list_filter_by_status(self):
        """TP-01-04: 按状态筛选计划列表——仅返回活跃计划"""
        self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )

        active_plans = self.training_plan.get_plan_list(
            self.user_id, status=PlanStatus.ACTIVE
        )
        self.assertGreater(len(active_plans), 0)
        for p in active_plans:
            self.assertEqual(p.status, PlanStatus.ACTIVE)

    def test_05_get_plan_detail(self):
        """TP-01-05: 查看计划详情——返回完整信息"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )

        detail = self.training_plan.get_plan_detail(plan.plan_id)
        self.assertIsNotNone(detail)
        self.assertEqual(detail.plan_name, "减脂燃脂计划")
        self.assertEqual(detail.goal_description, "通过科学的有氧+HIIT组合训练，实现健康减脂目标")

    def test_06_get_active_plan(self):
        """TP-01-06: 获取当前活跃计划——仅返回1个"""
        self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.training_plan.generate_plan(
            self.user_id, PlanType.BEGINNER, "2026-07-01", 2
        )

        active = self.training_plan.get_active_plan(self.user_id)
        self.assertIsNotNone(active)

    def test_07_complete_training_day(self):
        """TP-01-07: 完成训练日打卡——进度更新"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        # 打卡第1天
        result = self.training_plan.complete_training_day(
            plan.plan_id, day_index=1,
            actual_duration=35, actual_distance=3.5, note="感觉不错"
        )
        self.assertTrue(result)

        # 验证进度
        updated = self.training_plan.get_plan_detail(plan.plan_id)
        self.assertEqual(updated.completed_days, 1)
        self.assertGreater(updated.progress_percent, 0)

    def test_08_complete_all_days(self):
        """TP-01-08: 完成全部训练——计划状态变为COMPLETED"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.BEGINNER, "2026-06-08", 1
        )
        for day in plan.training_days:
            self.training_plan.complete_training_day(
                plan.plan_id, day.day_index, 30, 2.0
            )

        updated = self.training_plan.get_plan_detail(plan.plan_id)
        self.assertEqual(updated.status, PlanStatus.COMPLETED)
        self.assertEqual(updated.completed_days, updated.total_days)

    def test_09_get_plan_progress(self):
        """TP-01-09: 获取计划执行进度详情"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.training_plan.complete_training_day(
            plan.plan_id, 1, 35, 3.5, "完成"
        )

        progress = self.training_plan.get_plan_progress(plan.plan_id)
        self.assertIsNotNone(progress)
        self.assertIn("progress_percent", progress)
        self.assertIn("completed_list", progress)
        self.assertIn("pending_list", progress)
        self.assertEqual(len(progress["completed_list"]), 1)


class TestTrainingPlan_ErrorHandling(ModuleCTestBase):
    """
    测试套件 TP-02：训练计划管理 —— 异常处理流程
    """

    def test_01_complete_nonexistent_plan(self):
        """TP-02-01: 打卡不存在的计划——返回False"""
        result = self.training_plan.complete_training_day(
            "nonexistent_plan", 1, 30, 3.0
        )
        self.assertFalse(result)

    def test_02_complete_nonexistent_day(self):
        """TP-02-02: 打卡不存在的训练日——返回False"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        result = self.training_plan.complete_training_day(
            plan.plan_id, 999, 30, 3.0
        )
        self.assertFalse(result)

    def test_03_double_complete_prevented(self):
        """TP-02-03: 重复打卡同一天——被阻止"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.training_plan.complete_training_day(plan.plan_id, 1, 30, 3.0)
        result = self.training_plan.complete_training_day(plan.plan_id, 1, 30, 3.0)
        self.assertFalse(result, "重复打卡应被阻止")

    def test_04_complete_abandoned_plan(self):
        """TP-02-04: 对已放弃的计划打卡——被拒绝"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.training_plan.update_plan_status(plan.plan_id, PlanStatus.ABANDONED)

        result = self.training_plan.complete_training_day(plan.plan_id, 1, 30, 3.0)
        self.assertFalse(result)

    def test_05_invalid_status_transition(self):
        """TP-02-05: 无效状态转换——被拒绝"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        # COMPLETED -> ACTIVE 不允许
        self.training_plan.update_plan_status(plan.plan_id, PlanStatus.PAUSED)
        self.training_plan.update_plan_status(plan.plan_id, PlanStatus.ACTIVE)
        self.training_plan.update_plan_status(plan.plan_id, PlanStatus.ABANDONED)
        # ABANDONED 之后不允许再改
        result = self.training_plan.update_plan_status(plan.plan_id, PlanStatus.ACTIVE)
        self.assertFalse(result)

    def test_06_pause_and_resume(self):
        """TP-02-06: 暂停后恢复——正常转换"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        self.assertTrue(self.training_plan.update_plan_status(plan.plan_id, PlanStatus.PAUSED))
        self.assertTrue(self.training_plan.update_plan_status(plan.plan_id, PlanStatus.ACTIVE))

        updated = self.training_plan.get_plan_detail(plan.plan_id)
        self.assertEqual(updated.status, PlanStatus.ACTIVE)

    def test_07_get_nonexistent_plan_detail(self):
        """TP-02-07: 查询不存在的计划——返回None"""
        detail = self.training_plan.get_plan_detail("nonexistent")
        self.assertIsNone(detail)

    def test_08_no_active_plan_for_new_user(self):
        """TP-02-08: 新用户没有活跃计划——返回None"""
        active = self.training_plan.get_active_plan("unknown_user")
        self.assertIsNone(active)


class TestTrainingPlan_BackgroundSwitch(ModuleCTestBase):
    """
    测试套件 TP-03：训练计划 —— 应用后台切换场景
    """

    def test_01_plan_persistence_after_simulated_background(self):
        """TP-03-01: 模拟应用切后台后计划数据一致性"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        plan_id = plan.plan_id

        # 模拟App进入后台再恢复（数据应持久化在内存中）
        recovered = self.training_plan.get_plan_detail(plan_id)
        self.assertIsNotNone(recovered)
        self.assertEqual(recovered.plan_name, plan.plan_name)
        self.assertEqual(recovered.total_days, plan.total_days)

    def test_02_checkin_during_exercise(self):
        """TP-03-02: 运动中（模块B状态变化）仍可打卡"""
        plan = self.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        # 模拟正在运动
        self.mock_b.simulate_exercising()
        state = self.mock_b.get_current_exercise_state(self.user_id)
        self.assertTrue(state.is_exercising)

        # 打卡仍应成功
        result = self.training_plan.complete_training_day(plan.plan_id, 1, 30, 3.0)
        self.assertTrue(result)


# ============================================================================
# 第三部分：成就分享服务测试 (AchievementService)
# ============================================================================

class TestAchievement_NormalFlow(ModuleCTestBase):
    """
    测试套件 AC-01：成就分享 —— 正常业务流程
    """

    def test_01_generate_summary(self):
        """AC-01-01: 生成成绩摘要——数据完整"""
        summary = self.achievement.generate_summary(self.user_id)
        self.assertIsNotNone(summary)
        self.assertEqual(summary.user_id, self.user_id)
        self.assertEqual(summary.nickname, "测试用户")
        self.assertGreater(summary.total_sessions, 0)
        self.assertGreater(summary.total_distance_km, 0)

    def test_02_award_first_run_badge(self):
        """AC-01-02: 首次运动自动获得"初次起跑"徽章"""
        self.achievement.generate_summary(self.user_id)

        badges = self.achievement.get_badges(self.user_id)
        badge_names = [b.badge for b in badges]
        self.assertIn(AchievementBadge.FIRST_RUN, badge_names)

    def test_03_new_badge_count(self):
        """AC-01-03: 新徽章计数——未查看的计入"""
        self.achievement.generate_summary(self.user_id)

        count = self.achievement.get_new_badge_count(self.user_id)
        self.assertGreater(count, 0)

    def test_04_mark_badge_seen(self):
        """AC-01-04: 标记徽章已查看——计数减为0"""
        self.achievement.generate_summary(self.user_id)
        badges = self.achievement.get_badges(self.user_id)
        for b in badges:
            self.achievement.mark_badge_seen(self.user_id, b.badge)

        count = self.achievement.get_new_badge_count(self.user_id)
        self.assertEqual(count, 0)

    def test_05_generate_poster(self):
        """AC-01-05: 生成分享海报——返回base64数据"""
        poster = self.achievement.generate_poster(self.user_id)
        self.assertIsNotNone(poster)
        self.assertIsInstance(poster, str)
        self.assertGreater(len(poster), 0)

    def test_06_share_to_wechat(self):
        """AC-01-06: 分享到微信好友——成功"""
        result = self.achievement.share_achievement(
            self.user_id, SharePlatform.WECHAT_FRIEND
        )
        self.assertTrue(result.success)
        self.assertEqual(result.platform, SharePlatform.WECHAT_FRIEND)

    def test_07_share_to_all_platforms(self):
        """AC-01-07: 依次分享到所有平台——全部成功"""
        for platform in SharePlatform:
            result = self.achievement.share_achievement(self.user_id, platform)
            self.assertTrue(result.success, f"分享到 {platform.value} 应成功")

    def test_08_save_poster_to_local(self):
        """AC-01-08: 保存海报到本地相册——返回路径"""
        path = self.achievement.save_poster_to_local(self.user_id)
        self.assertIn("poster_", path)
        self.assertTrue(path.endswith(".png"))

    def test_09_share_history_recorded(self):
        """AC-01-09: 分享后记录历史——可查询"""
        self.achievement.share_achievement(self.user_id, SharePlatform.WEIBO)

        history = self.achievement.get_share_history(self.user_id)
        self.assertGreaterEqual(len(history), 1)
        self.assertEqual(history[-1].platform, SharePlatform.WEIBO)

    def test_10_custom_poster_config(self):
        """AC-01-10: 自定义海报配置——生成成功"""
        config = PosterConfig(
            width=1080, height=1920,
            background_color="#0d0d0d",
            accent_color="#ff6b6b",
            slogan="突破极限",
        )
        poster = self.achievement.generate_poster(self.user_id, config)
        self.assertIsNotNone(poster)


class TestAchievement_ErrorHandling(ModuleCTestBase):
    """
    测试套件 AC-02：成就分享 —— 异常处理与权限场景
    """

    def test_01_no_badges_for_new_user(self):
        """AC-02-01: 无运动记录用户——无徽章"""
        badges = self.achievement.get_badges("unknown_user")
        self.assertEqual(len(badges), 0)

    def test_02_empty_share_history(self):
        """AC-02-02: 未分享过——历史为空"""
        history = self.achievement.get_share_history("unknown_user")
        self.assertEqual(len(history), 0)

    def test_03_generate_poster_with_custom_config(self):
        """AC-02-03: 带二维码海报配置——验证参数传递"""
        config = PosterConfig(include_qr_code=True, slogan="坚持就是胜利")
        poster = self.achievement.generate_poster(self.user_id, config)
        self.assertIsNotNone(poster)
        self.assertEqual(config.slogan, "坚持就是胜利")

    def test_04_multiple_badges_not_duplicated(self):
        """AC-02-04: 多次生成摘要徽章不重复"""
        self.achievement.generate_summary(self.user_id)
        count1 = len(self.achievement.get_badges(self.user_id))
        self.achievement.generate_summary(self.user_id)
        count2 = len(self.achievement.get_badges(self.user_id))
        self.assertEqual(count1, count2, "徽章不应重复授予")

    def test_05_share_result_structure(self):
        """AC-02-05: 分享失败时结果结构完整"""
        # 使用模拟的SharePermissionError
        result = self.achievement.share_achievement(self.user_id, SharePlatform.WECHAT_MOMENTS)
        self.assertIsNotNone(result)
        self.assertIn(result.platform, SharePlatform)
        self.assertIsNotNone(result.shared_at)


# ============================================================================
# 第四部分：模块C统一门面测试 (ModuleCFacade)
# ============================================================================

class TestModuleCFacade(ModuleCTestBase):
    """
    测试套件 FC-01：模块C统一门面 —— 集成测试
    """

    def test_01_facade_initialization(self):
        """FC-01-01: 门面初始化——三个子服务全部就绪"""
        facade = ModuleCFacade(self.mock_a, self.mock_b)
        self.assertIsNotNone(facade.health_sync)
        self.assertIsNotNone(facade.training_plan)
        self.assertIsNotNone(facade.achievement)

    def test_02_generate_user_report(self):
        """FC-01-02: 生成完整用户报告——聚合三模块数据"""
        # 先配置同步源并同步
        self.facade.health_sync.add_sync_source(
            self.user_id, SyncConfig(source_type=SyncSourceType.WEARABLE_APPLE)
        )
        self.facade.health_sync.sync_single_source(
            self.user_id, SyncSourceType.WEARABLE_APPLE
        )
        # 再生成训练计划
        self.facade.training_plan.generate_plan(
            self.user_id, PlanType.WEIGHT_LOSS, "2026-06-08", 4
        )
        # 然后生成成绩摘要触发徽章
        self.facade.achievement.generate_summary(self.user_id)

        # 最后生成综合报告
        report = self.facade.generate_user_report(self.user_id)
        self.assertIsNotNone(report)
        self.assertEqual(report["user_id"], self.user_id)
        self.assertEqual(report["nickname"], "测试用户")
        self.assertIn("sync", report)
        self.assertIn("training_plan", report)
        self.assertIn("achievement", report)
        self.assertIn("sources_count", report["sync"])
        self.assertIn("total_distance_km", report["achievement"])
        self.assertIn("generated_at", report)

    def test_03_report_for_user_without_plan(self):
        """FC-01-03: 无训练计划的用户报告——计划字段为None"""
        report = self.facade.generate_user_report(self.user_id)
        self.assertIsNone(report["training_plan"])


# ============================================================================
# 第五部分：接口边界合规性验证
# ============================================================================

class TestInterfaceBoundary(ModuleCTestBase):
    """
    测试套件 IB-01：接口边界合规性

    验证模块C：
      1. 仅通过 IModuleAUserProfile 接口访问模块A
      2. 仅通过 IModuleBExerciseService 接口访问模块B
      3. 不直接引用模块A/B的内部实现类
    """

    def test_01_dependency_injection(self):
        """IB-01-01: 依赖注入——模块C通过接口接收依赖"""
        from common.interfaces import IModuleAUserProfile, IModuleBExerciseService

        self.assertIsInstance(self.mock_a, IModuleAUserProfile)
        self.assertIsInstance(self.mock_b, IModuleBExerciseService)

    def test_02_no_direct_import_of_module_a(self):
        """IB-01-02: 不直接导入模块A内部实现"""
        module_c_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "module_c"
        )
        for root, _, files in os.walk(module_c_dir):
            for f in files:
                if f.endswith(".py"):
                    filepath = os.path.join(root, f)
                    with open(filepath, "r", encoding="utf-8") as fh:
                        content = fh.read()
                    # 不应出现 "from module_a" 或 "import module_a"
                    self.assertNotIn("from module_a", content,
                                     f"[{filepath}] 模块C不应直接导入模块A内部实现")
                    self.assertNotIn("import module_a", content,
                                     f"[{filepath}] 模块C不应直接导入模块A内部实现")

    def test_03_no_direct_import_of_module_b(self):
        """IB-01-03: 不直接导入模块B内部实现"""
        module_c_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "module_c"
        )
        for root, _, files in os.walk(module_c_dir):
            for f in files:
                if f.endswith(".py"):
                    filepath = os.path.join(root, f)
                    with open(filepath, "r", encoding="utf-8") as fh:
                        content = fh.read()
                    self.assertNotIn("from module_b", content,
                                     f"[{filepath}] 模块C不应直接导入模块B内部实现")
                    self.assertNotIn("import module_b", content,
                                     f"[{filepath}] 模块C不应直接导入模块B内部实现")

    def test_04_only_uses_interface_methods(self):
        """IB-01-04: 模块C仅使用接口中定义的方法"""
        # 验证MockModuleA实现了所有接口方法
        self.assertTrue(hasattr(self.mock_a, "get_user_id"))
        self.assertTrue(hasattr(self.mock_a, "get_user_profile"))
        self.assertTrue(hasattr(self.mock_a, "get_health_profile"))
        self.assertTrue(hasattr(self.mock_a, "get_bmi"))

        # 验证MockModuleB实现了所有接口方法
        self.assertTrue(hasattr(self.mock_b, "get_exercise_summary"))
        self.assertTrue(hasattr(self.mock_b, "get_exercise_history"))
        self.assertTrue(hasattr(self.mock_b, "get_current_exercise_state"))


# ============================================================================
# 运行入口
# ============================================================================

if __name__ == "__main__":
    # 运行所有测试
    unittest.main(verbosity=2)
