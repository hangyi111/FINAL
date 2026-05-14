#include <ros/ros.h>
#include <sensor_msgs/Imu.h>
#include <tf2/utils.h>
#include <geometry_msgs/Twist.h>
#include <angles/angles.h>

double current_yaw = 0.0;
bool imu_received = false;

// IMU 回调函数：用于实时监控当前的偏航角
void imu_callback(const sensor_msgs::Imu::ConstPtr& imu_msg) {
    // 获取四元数并转换为 Yaw
    double yaw = tf2::getYaw(imu_msg->orientation);
    current_yaw = yaw;
    imu_received = true;

    // 打印当前角度，方便调试
    ROS_INFO_THROTTLE(1.0, "Current Yaw: %.2f rad", current_yaw);
}

int main(int argc, char** argv) {
    ros::init(argc, argv, "imu_continuous_rotation");
    ros::NodeHandle nh;

    // 订阅 IMU 数据（可选，如果只是盲转可以不看数据，但建议保留以观察状态）
    ros::Subscriber imu_sub = nh.subscribe<sensor_msgs::Imu>("/imu/data", 10, imu_callback);
    
    // 发布速度控制
    ros::Publisher rotate_pub = nh.advertise<geometry_msgs::Twist>("/cmd_vel", 10);

    // 设置循环频率（例如 20Hz）
    ros::Rate rate(20);

    ROS_INFO("Start continuous rotation...");

    // 只要 ROS 运行正常，就一直循环
    while (ros::ok()) {
        geometry_msgs::Twist cmd_vel;
        
        // 设置角速度（正值为左转，负值为右转）
        cmd_vel.angular.z = 0.5; // 0.5 rad/s
        cmd_vel.linear.x = 0.0;

        // 持续发布速度指令
        rotate_pub.publish(cmd_vel);

        ros::spinOnce(); // 处理回调函数更新 current_yaw
        rate.sleep();    // 按照设定频率休眠
    }

    // 节点退出时（如 Ctrl+C），发送停止指令
    geometry_msgs::Twist stop_vel;
    stop_vel.angular.z = 0.0;
    rotate_pub.publish(stop_vel);
    ROS_INFO("Stopped rotation.");

    return 0;
}
