// 가을과 봄의 빛깔 (#33, Claude가 정한 결정): 계절이 바뀌면 world.gd가 autumn_amount나 spring_amount를 1로 올린다.
// 늦여름과 겨울에는 둘 다 0이라서 색을 그대로 돌려준다. 겨울의 눈은 snow.gdshaderinc에 있다.
// 빛깔은 참고 그림(references/farm-autumn.jpg, farm-spring.jpg)에서 잰 선형 값의 비율(밝기 1로 나눈 값)이다.
global uniform float autumn_amount;
global uniform float spring_amount;

// 풀밭과 이끼, 히스의 풀빛. n(0~1)은 자리마다의 차이, k는 옮기는 정도
vec3 season_green(vec3 c, float n, float k) {
	if (autumn_amount + spring_amount < 0.001) return c;
	float y = dot(c, vec3(0.30, 0.59, 0.11));
	// 가을 풀밭: 그림의 풀밭은 (1.49, 0.89, 0.25)다. 덜 마른 자리와 붉게 바랜 자리가 섞인다
	c = mix(c, y * mix(vec3(1.26, 1.00, 0.30), vec3(1.62, 0.84, 0.25), n), autumn_amount * k);
	// 봄 풀밭: 새싹이라 여름보다 밝고 덜 누렇다
	return mix(c, y * 1.06 * mix(vec3(0.88, 1.15, 0.36), vec3(1.04, 1.09, 0.33), n), spring_amount * k);
}

// 자작나무의 잎: 가을에는 노란색에서 주황색, 봄에는 옅은 연두색. n은 나무나 뭉치마다의 차이
vec3 season_birch(vec3 c, float n) {
	if (autumn_amount + spring_amount < 0.001) return c;
	float y = dot(c, vec3(0.30, 0.59, 0.11));
	c = mix(c, y * mix(vec3(1.95, 1.12, 0.14), vec3(2.20, 0.84, 0.14), n), autumn_amount * 0.95);
	return mix(c, y * 1.12 * mix(vec3(0.93, 1.13, 0.38), vec3(1.06, 1.08, 0.33), n), spring_amount * 0.85);
}
