// Build against the exact SONIC checkout used for the offline decoder.
#include <vector>
#include "policy_parameters.hpp"
#include <iostream>
#include <iomanip>
template<class T> void emit(const T& values) {
    std::cout << '[';
    for(size_t i=0; i<values.size(); i++) std::cout << (i ? "," : "") << values[i];
    std::cout << ']';
}
int main() {
    std::cout << std::setprecision(17) << "[";
    emit(default_angles); std::cout << ",";
    emit(g1_action_scale); std::cout << ",";
    emit(isaaclab_to_mujoco); std::cout << ",";
    emit(mujoco_to_isaaclab); std::cout << "]\n";
}
