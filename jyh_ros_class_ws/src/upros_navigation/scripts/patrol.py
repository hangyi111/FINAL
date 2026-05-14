#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import rospy
import actionlib
import pyttsx3
import cv2
import apriltag
from sensor_msgs.msg import Image
from move_base_msgs.msg import MoveBaseAction, MoveBaseGoal
from geometry_msgs.msg import Twist
from cv_bridge import CvBridge, CvBridgeError
from std_srvs.srv import Empty

class PatrolRobot:
    def __init__(self):
        rospy.init_node("patrol_exam_node", anonymous=True)
        
        self.tag_found = False
        
        # ==========================================
        # 🎙️ 语音模块：中文 + 正常语速
        # ==========================================
        self.engine = pyttsx3.init()
        voices = self.engine.getProperty('voices')
        for voice in voices:
            if 'zh' in voice.languages or 'zh' in voice.id: 
                self.engine.setProperty('voice', voice.id)
                break
        self.engine.setProperty('rate', 150) 
        
        rospy.loginfo("📷 正在初始化原生 OpenCV 视觉识别模块...")
        self.bridge = CvBridge()
        self.tag_detector = apriltag.Detector(apriltag.DetectorOptions(families='tag36h11'))
        rospy.Subscriber('/camera/color/image_raw', Image, self.image_callback)
        
        self.vel_pub = rospy.Publisher('/cmd_vel', Twist, queue_size=5)
        
        rospy.loginfo("⏳ 等待 move_base 服务连接...")
        self.client = actionlib.SimpleActionClient('move_base', MoveBaseAction)
        self.client.wait_for_server()
        rospy.loginfo("✅ 成功连接到 move_base！期末实战巡逻节点已启动！")

    def image_callback(self, msg):
        """原生 CV2 识别 AprilTag"""
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")
            gray_frame = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
            tags = self.tag_detector.detect(gray_frame)
            
            for tag in tags:
                if tag.tag_id == 1:
                    if not self.tag_found:
                        rospy.loginfo("🎯 [原生视觉] 成功捕捉到 ID=1 的 AprilTag！")
                    self.tag_found = True
        except CvBridgeError as e:
            rospy.logwarn_throttle(5, f"图像转换异常: {e}")

    def speak(self, text):
        rospy.loginfo(f"🔊 语音播报：{text}")
        self.engine.say(text)
        self.engine.runAndWait()

    def safe_go(self, x, y, z, w, timeout=90):
        """还原为最原始、最能走的导航逻辑"""
        try:
            clear_costmaps = rospy.ServiceProxy('/move_base/clear_costmaps', Empty)
        except rospy.ServiceException:
            clear_costmaps = None

        goal = MoveBaseGoal()
        goal.target_pose.header.frame_id = "map"
        goal.target_pose.header.stamp = rospy.Time.now()
        goal.target_pose.pose.position.x = x
        goal.target_pose.pose.position.y = y
        goal.target_pose.pose.orientation.z = z
        goal.target_pose.pose.orientation.w = w

        self.client.send_goal(goal)
        start_time = rospy.Time.now()
        retry_count = 0
        
        rospy.loginfo(f"🚀 出发直达目标点: ({x:.3f}, {y:.3f})")

        while not rospy.is_shutdown():
            # 1. 超时判断
            if (rospy.Time.now() - start_time).to_sec() > timeout:
                rospy.logerr("❌ 严重超时！放弃该点")
                self.client.cancel_all_goals()
                return False

            # 2. 等待结果 (非阻塞轮询)
            finished_within_time = self.client.wait_for_result(rospy.Duration(1.0))
            state = self.client.get_state()

            if finished_within_time:
                if state == actionlib.GoalStatus.SUCCEEDED:
                    rospy.loginfo("✅ 成功到达并对准目标！")
                    return True
                else:
                    # 失败了就原地清一下地图重试，不搞复杂倒车
                    retry_count += 1
                    rospy.logwarn(f"⚠️ 路径受阻，原地清理地图重试 ({retry_count}/3)...")
                    if retry_count >= 3:
                        rospy.logerr("❌ 连续3次失败，放弃当前点。")
                        self.client.cancel_all_goals()
                        return False
                    
                    if clear_costmaps is not None:
                        try:
                            clear_costmaps()
                        except:
                            pass
                    
                    rospy.sleep(2.0)
                    self.client.send_goal(goal)
            else:
                pass

        return False

    def scan_table(self):
        """干脆利落的摇头扫视"""
        twist = Twist()
        actions = [(0.6, 6), (-0.6, 12), (0.6, 6)]
        
        rospy.loginfo("👀 开始极速视野扫视...")
        for speed, ticks in actions:
            twist.linear.x = 0.0
            twist.angular.z = speed
            for _ in range(ticks):
                if self.tag_found:
                    rospy.loginfo("⚡ 发现目标，立刻执行急刹车！")
                    stop_twist = Twist()
                    self.vel_pub.publish(stop_twist)
                    return 
                    
                self.vel_pub.publish(twist)
                rospy.sleep(0.1)
                
        stop_twist = Twist()
        self.vel_pub.publish(stop_twist)

    def run(self):
        # ==========================================================
        # 📍 最新的精准坐标
        # ==========================================================
        waypoints = [
            (3.991,  0.140, -0.646, 0.763),  # 站1：左桌子
            (3.983, -1.514,  0.629, 0.778),  # 站2：右桌子
            (0.927, -0.688,  0.999, 0.049)   # 站3：终点
        ]

        for i, (x, y, z, w) in enumerate(waypoints):
            rospy.loginfo(f"\n📍 正在前往第 {i+1}/{len(waypoints)} 站...")
            
            success = self.safe_go(x, y, z, w, timeout=90)
            
            # 只有前两站扫描
            if success and (i == 0 or i == 1):
                rospy.loginfo("🔍 到达桌子前，准备进行视野扫描...")
                self.tag_found = False  
                self.scan_table()
                rospy.sleep(0.5) 
                
                if self.tag_found:
                    self.speak("已找到目标")
                else:
                    self.speak("未找到目标")

        self.speak("巡逻任务完成")
        rospy.loginfo("\n🎉 全部任务指令执行完毕，满分拿下！")

if __name__ == '__main__':
    try:
        robot = PatrolRobot()
        robot.run()
    except rospy.ROSInterruptException:
        rospy.loginfo("节点被手动终止。")
