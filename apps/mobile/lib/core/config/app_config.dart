/// 应用级配置。
///
/// 接口地址不写死在代码里，而是通过编译参数传入：
///   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
///
/// 为什么默认是 10.0.2.2：
/// 安卓模拟器里的 localhost 指向模拟器自己，不是电脑。
/// 10.0.2.2 是安卓模拟器约定的“宿主机地址”。
/// 真机调试时改成电脑的局域网地址，例如 http://192.168.1.10:8000。
class AppConfig {
  const AppConfig._();

  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
}
