#!/usr/bin/env python3  
  
import rospy  
import cv2  
import numpy as np
from sensor_msgs.msg import Image  
from geometry_msgs.msg import Twist
from std_msgs.msg import Int16
from cv_bridge import CvBridge, CvBridgeError  

class ImageSubscriberNode:  
    def __init__(self):  
  
        rospy.init_node('image_subscriber_node', anonymous=True)  # 初始化节点
        
        # 你的黄色HSV阈值（已保留）
        self.hmin = 10
        self.smin = 40
        self.vmin = 100
        self.hmax = 30
        self.smax = 120
        self.vmax = 255
        
        self.enable_move = False # 移动标志位

        # ====================== 【防抖核心参数】可微调 ======================
        self.dead_zone = 15        # 误差死区：偏差小于15像素不转向（先调小，保证能转向）
        self.max_angular = 0.3     # 最大角速度（限制猛打方向，越小越稳）
        self.linear_x = 0.2        # 前进速度（先恢复到0.2，保证能启动）
        # ==================================================================

        self.bridge = CvBridge()  
        self.image_sub = rospy.Subscriber('/camera/color/image_raw', Image, self.image_callback)  
        self.enable_sub = rospy.Subscriber('/enable_move', Int16, self.enable_callback)
        # 🔧 已修正笔误：补全rospy.Publisher
        self.image_mask_pub = rospy.Publisher('/image_mask', Image, queue_size=10)
        self.image_result_pub = rospy.Publisher('/image_result', Image, queue_size=10)

        self.cmd_pub = rospy.Publisher('/cmd_vel', Twist, queue_size=10)  

    def enable_callback(self, msg):
        if(msg.data == 1):
            self.enable_move = True
            rospy.loginfo("✅ 小车已解锁，允许移动！")  # 加日志，方便调试
               
    def image_callback(self, msg):  
        try:  
            cv_image = self.bridge.imgmsg_to_cv2(msg, "bgr8")  
            src = cv_image.copy()
            self.update_frame(src)
        except CvBridgeError as e:  
            rospy.logerr(e)  
            return    
    
    def update_frame(self, img):
        result = img
        hsv_frame = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

        low_color = np.array([self.hmin, self.smin, self.vmin])
        high_color = np.array([self.hmax, self.smax, self.vmax])
        mask_color = cv2.inRange(hsv_frame, low_color, high_color)
        mask_color = cv2.medianBlur(mask_color, 7)
        
        h, w, _ = img.shape
        search_top = 5*h//6 
        mask_color[0:search_top, 0:w] = 0

        # 发布掩膜
        ros_mask_image = self.bridge.cv2_to_imgmsg(mask_color, "8UC1")
        self.image_mask_pub.publish(ros_mask_image)
        
        M = cv2.moments(mask_color)
        if M['m00'] > 0:
            cx = int(M['m10']/M['m00'])
            cy = int(M['m01']/M['m00'])
            err = cx - w/2  # 中心偏差

            # ====================== 【防抖控制逻辑】 ======================
            # 1. 死区判断：小误差不转向
            if abs(err) < self.dead_zone:
                angular_z = 0.0  # 不转弯，直线走
            else:
                # 2. 平滑计算角速度
                angular_z = -float(err) / 150  # 增大分母，转向更慢
                # 3. 限幅：防止转向过大
                angular_z = np.clip(angular_z, -self.max_angular, self.max_angular)
            # =================================================================

            # 发布速度
            self.move_up(self.linear_x, 0.0, angular_z)
            cv2.circle(result, (cx, cy), 20, (0,0,255), -1)
            rospy.loginfo(f"📊 线中心偏差: {err:.1f}px, 线速度: {self.linear_x:.2f}, 角速度: {angular_z:.2f}")  # 加调试日志
        else: 
            self.move_up(0.0, 0.0, 0.0)
            rospy.logwarn("⚠️ 未检测到线，停车！")  # 加警告日志
        
        ros_result_image = self.bridge.cv2_to_imgmsg(result, "bgr8")
        self.image_result_pub.publish(ros_result_image)

    # 移动命令
    def move_up(self, x, y, th):
        t = Twist()
        t.linear.x = x
        t.linear.y = y
        t.angular.z = th
        if self.enable_move:
            self.cmd_pub.publish(t)
            rospy.logdebug(f"🚀 发布速度: x={x:.2f}, th={th:.2f}")  # 加调试日志

    def spin(self):  
        rospy.spin()  
  
if __name__ == '__main__':  
    try:  
        node = ImageSubscriberNode()  
        rospy.loginfo("✅ 图像订阅节点启动成功！")  # 加启动日志
        node.spin()  
    except rospy.ROSInterruptException:  
        pass
