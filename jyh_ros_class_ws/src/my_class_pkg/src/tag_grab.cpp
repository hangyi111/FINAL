#include "tf2_ros/transform_listener.h"
#include "tf2_geometry_msgs/tf2_geometry_msgs.h"
#include "geometry_msgs/TransformStamped.h"
#include "upros_message/ArmPosition.h"
#include "std_srvs/Empty.h"
#include <ros/ros.h>
#include <cmath>
#include <algorithm>

// 解决编译错误：改名为 delay
void delay(double second) {
    ros::Duration(second).sleep();
}

// 暴力锁死：在移动过程中强行维持夹紧状态
void force_lock(ros::ServiceClient& grab_client, int times) {
    std_srvs::Empty empty_srv;
    for(int i=0; i<times; i++) {
        grab_client.call(empty_srv);
        ros::Duration(0.05).sleep(); 
    }
}

int main(int argc, char **argv)
{
    ros::init(argc, argv, "tag_grab_final_v2");
    ros::AsyncSpinner spinner(1);
    spinner.start();
    ros::NodeHandle nh;

    ros::ServiceClient arm_move_open = nh.serviceClient<upros_message::ArmPosition>("/upros_arm_control/arm_pos_service_open");
    ros::ServiceClient arm_zero = nh.serviceClient<std_srvs::Empty>("/upros_arm_control/zero_service");
    ros::ServiceClient arm_grab = nh.serviceClient<std_srvs::Empty>("/upros_arm_control/grab_service");
    ros::ServiceClient arm_release = nh.serviceClient<std_srvs::Empty>("/upros_arm_control/release_service");

    tf2_ros::Buffer buffer;
    tf2_ros::TransformListener listener(buffer);

    geometry_msgs::TransformStamped tfs_1;
    ROS_INFO("Searching for tag_1...");
    while (ros::ok()) {
        try {
            tfs_1 = buffer.lookupTransform("arm_base_link", "tag_1", ros::Time(0), ros::Duration(2.0));
            break;
        } catch (tf2::TransformException &ex) {
            delay(1.0);
        }
    }

    // ==========================================================
    // 坐标微调逻辑：
    // x: 左右保持不变
    // y: 原来+30，现在向前2cm -> 30 + 20 = 50
    // z: 原来+40，现在向下5cm -> 40 - 50 = -10
    // ==========================================================
    int x = -int(tfs_1.transform.translation.y * 1000);
    int y =  int(tfs_1.transform.translation.x * 1000) + 50;  // 👈 向前 2cm
    int z =  int(tfs_1.transform.translation.z * 1000) - 10;  // 👈 向下 5cm

    ROS_INFO("Final Target -> X:%d Y:%d Z:%d", x, y, z);

    std_srvs::Empty empty_srv;
    upros_message::ArmPosition move_srv;

    // --- 执行流程 ---

    // 1. 彻底张开
    arm_release.call(empty_srv);
    delay(2.0);

    // 2. 移动到抓取点
    move_srv.request.x = x;
    move_srv.request.y = y;
    move_srv.request.z = z;
    arm_move_open.call(move_srv);
    delay(5.0); 

    // 3. 抓取并初次锁死
    ROS_INFO("GRABBING...");
    force_lock(arm_grab, 10); 

    // 4. 抬升阶段（关键：防止移动时松开）
    ROS_INFO("LIFTING...");
    move_srv.request.z = z + 100; // 向上拎起10cm
    arm_move_open.call(move_srv);
    force_lock(arm_grab, 20);    // 在抬升动作期间疯狂发抓取指令
    delay(2.0);

    // 5. 回零阶段（关键：防止回零时松开）
    ROS_INFO("RETURNING...");
    arm_zero.call(empty_srv);
    for(int i=0; i<40; i++) {    // 持续4秒不断发抓取指令
        arm_grab.call(empty_srv);
        ros::Duration(0.1).sleep();
    }

    ROS_INFO("DONE");
    ros::shutdown();
    return 0;
}
